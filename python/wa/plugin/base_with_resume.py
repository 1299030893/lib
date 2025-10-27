import time
import types
import os
import traceback
import urllib.parse
import json
import codecs
from wa.plugin import lp, ep, transfer_worker_minimum, get_handle, get_size, is_resumable_url, is_model_id, \
    STATUS_ERROR, STATUS_TRANSFERRING, STATUS_COMPLETE, STATUS_ABORTED, STATUS_ERROR_NOFILE, db_factory, get_url_info, \
    EXCEPT_MSG_FAILED_ACCESS_SOURCE, EXCEPT_MSG_FAILED_HTTP_GET_FILE_HANDLE, EXCEPT_MSG_FAILED_GET_SEND_DATA, ERR_CATEGORY_NO_FILE_BY_EXCEPT_MSGS


SUPPORT_UPLOAD_HIGH_RATE_MODELS = ["LYNX", "COUGAR", "OCELOT"]

## ジョブパラメータ取得処理.
#  @param job ジョブID.
#  @return 設定ID、転送元URLリスト、総転送バイト数、転送済バイト数.
def _get_job_parameters(job):
    # データベースを取得する.
    dbase = db_factory()

    setting_id  = 0
    urls_json  = ""
    total_bytes = 0
    transferred_bytes_json = ""

    try:
        sql = "select setting_id, urls_json, total_bytes, transferred_bytes_json from transfer_jobs where id=%d limit 1" % job

        # sqlに記述したSQLコマンドを実行し、データベースからジョブ情報を読み出す.
        data = dbase.execute(sql).fetchall()

        # ジョブ情報から設定ID、転送元URLリスト、総転送バイト数、転送済バイト数を取得する.
        setting_id, urls_json, total_bytes, transferred_bytes_json = data[0]
    except Exception as ex:
        ep(ex)

    # データベースをクローズする.
    dbase.close()

    # 設定ID、転送元URLリスト、総転送バイト数、転送済バイト数を返す.
    return setting_id, urls_json, total_bytes, transferred_bytes_json

## URLからのファイル名切り出し処理.
#  @param url 転送元ファイルURL.
#  @return 転送元ファイル名.
def _url2filename(url):
    """ Simple helper function to return final part of path, stripping URL params.
        http://www.example.com/test?a=b&c=d -> test
        http://www.example.com/abc/ -> abc
    """
    # URLから階層パスとクエリ要素を取得する.
    _, _, path, _, query, _ = urllib.parse.urlparse(url)

    # クエリ要素があった場合.
    if query:
        # クエリ要素を解析し、辞書を取得する.
        qpar = urllib.parse.parse_qs(query)

        # クエリ辞書から'destClipName'を取得する.
        redirName = qpar.get('destClipName', None)

        # 'destClipName'があった場合.
        if redirName:
            # 'destClipName'の設定値にpathの'.'以降を結合して返す.
            return redirName[0] + path[path.rfind('.'):]

    # クエリ要素がなかった場合は、pathの最後の'/'の次以降を返す.
    return path[path.rfind('/')+1:]

## 転送元ファイルURLからのファイル拡張子取得処理.
#  @param url 転送元ファイルURL.
#  @return ファイル拡張子.
def _url_ext_upper(url):
    result = ""
    try:
        # 転送元ファイルURLからファイルの拡張子を取得する.
        result = os.path.splitext(url)[1]

        # 取得した拡張子を大文字に置換する.
        result = result.upper()
    except Exception as ex:
        ep(ex)

    return result

## 転送処理基底(再開)クラス.
class TransferWorkerBaseResume(transfer_worker_minimum):
    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param manager 生成元クラス.
    #  @param upload_setting 転送設定.
    #  @param transfer_setting 転送先設定.
    #  @param urllist 転送元ファイルURLリスト.
    #  @return なし.
    def __init__(self, manager, upload_setting, transfer_setting, urllist):
        """ Override adds variables for resuming previous upload state. """

        # Sort URL list in reverse file type order (i.e. XML first, PPN, MP4/MXF last).
        sorted_url_list = sorted(urllist, key=_url_ext_upper, reverse=True)

        transfer_worker_minimum.__init__(self, manager, upload_setting, transfer_setting, sorted_url_list)

        self.reader = None
        self.failure_reason = None
        self.filesize_already_transferred = []
        self.filesize = 0
        self.resumable = True
        self.job_id = manager.worker_job_id
        self.setting_id, _, self.total_size, _ = _get_job_parameters(self.job_id)

        # Stuff to handle update of percentage complete.
        self.last_percent_complete = -1
        self.updated_time = time.time()
        # Override chunk size to minimize chunks (3G 200kbps uplink -> 40s/MB. 10s for 256KB. 20+s timeout suggested)
        self.chunksize = 256 * 1024

        self.is_support_high_rate_model = False
        # ファイル転送高速化対応機種の場合(LYNX,COUGAR,OCELOT)
        if is_model_id(SUPPORT_UPLOAD_HIGH_RATE_MODELS):
            self.is_support_high_rate_model = True

    ## 転送実行処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def run(self):
        """ Override from base."""
        lp("transfer start")

        # エラーフラグをFalseで初期化する.
        transfer_error = False

        # ジョブリストがリストオブジェクトでない場合.
        # Safety checks - make sure we've got a list for the URLs
        if not isinstance(self.urllist, list):
            # エラーフラグをTrueにする.
            transfer_error = True

            ep("worker URL list not a list type")

            # データベース上の転送状態にSTATUS_ERRORを設定する.
            self.update_status(STATUS_ERROR)

            return

        lp("total bytes to transfer in job = " + str(self.total_size))

        # 中止要求を受けていない場合.
        if not self.stopreq:
            # データベース上の転送状態にSTATUS_TRANSFERRINGを設定する.
            self.update_status(STATUS_TRANSFERRING)

            # HTTP通信開始.
            self._start_transfer()

        # 中止要求を受けておらず、認証OKの場合.
        if not self.stopreq and self._auth():
            # ジョブパラメータから転送元ファイルのURLと転送済サイズのパラメータ文字列を取得する.
            _, urls_json, _, transferred_bytes_json = _get_job_parameters(self.job_id)

            # 転送済サイズのパラメータ文字列がある場合.
            if transferred_bytes_json != '':
                # データベースから転送済サイズを取得する.
                self.filesize_already_transferred = json.loads(transferred_bytes_json)

            # 転送済サイズのリストを初期化する(未転送のインデックスには0を設定する).
            for i, ul in enumerate(self.urllist):
                try:
                    self.filesize_already_transferred[i]
                except Exception:
                    self.filesize_already_transferred.append(0)

            # 転送進捗状況を更新する.
            self.__report_transferred_status(True)

            # ファイル処理ループ.
            # 転送元URLリストから順次URLを読み出し転送を行う.
            for url in self.urllist:
                url_started = False

                # 転送元ファイル数を取得する.
                listnum = self._get_url_listnum(url, self.urllist)

                # 転送ファイルURLがUNICODEの場合.
                if type(url) == str:
                    lp("url type : " + str(type(url)))
                    lp("change url type : unicode -> str")

                    # Unicodeの文字列をUTF-8の文字コードのASCII文字列に変換する.
                    url = url

                # Get the file length, and pass that to _start_url (which will prepare for the upload using the file
                # length for quota allocation etc). _start_url returns the current uploaded amount of the file, if any.
                # Then, when preparing the reader, seek to that point. May even only need to _end_url on it.
                try:
                    lp("transferring file " + url)

                    # URLを情報単位に切り分ける.
                    scheme, host, media, path, qparams = get_url_info(url)
                    # ※上記の切り分けた各情報は未使用なので不要では？.

                    from_mediapro = False
                    # トリム転送フラグ（True:トリム転送）
                    is_trim = "inFrame" in qparams and "outFrame" in qparams
                    #転送高速化対応機種(LYNX", "COUGAR", "OCELOT")の本線転送ファイルの場合
                    if self.is_support_high_rate_model and not is_trim and media in ("A", "B"):
                        from_mediapro = True
                    # 転送元ファイルサイズを取得する.
                    self.filesize = get_size(url, False, self.urllist, from_mediapro=from_mediapro)

                    # 転送元ファイルサイズが0の場合.
                    if self.filesize == 0:
                        raise IOError(EXCEPT_MSG_FAILED_ACCESS_SOURCE)

                    # 転送元ファイルの再開可能の可否を取得する.
                    self.resumable = is_resumable_url(url)

                    # 転送元ファイルの再開可能の場合.
                    if not self.resumable:
                        lp("Not a resumable file")
                    # ※self.resumableは上記のログの出力判定にしか使用していので不要では？.

                    # URL開始処理を実行し、結果が正常の場合.
                    if self._start_url(url, listnum):
                        url_started = True      # Remember to _end_url.

                        # May have part of the file uploaded - update what's been transferred...
                        # 当該ファイルの転送済サイズが0より大きい場合.
                        if self.filesize_already_transferred[listnum] > 0:
                            # 進捗状況を更新する.
                            self.__report_transferred_status(True)

                        # 読み出し済データサイズを更新する.
                        self._init_reader(url, listnum)

                        # 転送元ファイルハンドルがある場合.
                        if self.reader:         # Won't get reader if already read file.
                            # 転送元ファイルが再開情報に対応している場合.
                            if getattr(self.reader, "get_resume_info", None) != None:
                                # 転送元ファイルから再開情報を取得する.
                                resume_info = self.reader.get_resume_info()

                                # 再開情報が取得できた場合.
                                if resume_info not in [None, "None", ""]:
                                    # データベース上の再開情報を更新する.
                                    self.update_resume_info(resume_info)

                            # ファイル本体送信用のCURLの設定を行う.
                            self._prepare_to_send_file_body()

                            # 転送元ファイルを256KByteずつ順次読み出し転送する.
                            transfer_error = not self._process_file_body(listnum)
                        else:
                            raise IOError(EXCEPT_MSG_FAILED_ACCESS_SOURCE)
                    # 転送準備結果が異常の場合.
                    else:
                        ep("_start_url failed")

                        # エラーフラグにTrueを設定する.
                        transfer_error = True
                except Exception as ex:
                    # エラーフラグにTrueを設定する.
                    transfer_error = True
                    ep(ex)
                    traceback.print_exc()

                    if str(ex) in ERR_CATEGORY_NO_FILE_BY_EXCEPT_MSGS:
                        self.failure_reason = STATUS_ERROR_NOFILE
                finally:
                    # 転送元ファイルハンドルがある場合.
                    if self.reader:
                        # ファイルをクローズする.
                        self.reader.close()

                    # 転送開始フラグがTrueの場合.
                    if url_started:
                        # URL終了処理を行う.
                        endedOK = self._end_url(url, not (transfer_error or self.stopreq), listnum) # Potential 'check-in' process.

                        # エラーフラグにURL終了処理の結果を反映させる.
                        transfer_error = transfer_error or not endedOK
                # エラーフラグがTrueか、中止要求を受信していた場合.
                if transfer_error or self.stopreq:
                    # ファイル処理ループを抜ける.
                    break
                # ファイル処理ループ終端.
        elif self.stopreq:
            lp("aborted")
        else:
            ep("TRANSFER ERROR 01: authorization failed")

            # エラーフラグにTrueを設定する.
            transfer_error = True

        lp("transfer end")

        # 転送終了処理を行う.
        self._end_transfer()

        # エラーフラグがTrueで中止要求を受けていない場合.
        if transfer_error and not self.stopreq:
            # データベース上の転送状態にself.failure_reasonもしくはSTATUS_ERRORを設定する.
            self.update_status(self.failure_reason if self.failure_reason != None else STATUS_ERROR)
        # 中止要求を受けている場合.
        elif self.stopreq:
            lp("stopreq")
        else:
            # データベース上の転送状態にSTATUS_COMPLETEを設定する.
            self.update_status(STATUS_COMPLETE)

    ## 転送元ファイルハンドル取得処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param listnum 転送元ファイルインデックス.
    #  @return なし.
    def _init_reader(self, url, listnum):
        self.reader = None

        # 転送元ファイルよりデータベース上の転送ファイル毎の転送済サイズが大きい場合.
        if self.filesize <= self.filesize_already_transferred[listnum]:
            lp('skipping file ' + url)
        else:
            # Open the file and seek into it the currently-uploaded amount.
            # データベースから再開情報を取得する.
            resume_info = self.upload_setting["resume_info"]

            # 再開情報が設定されていた場合は、文字列に変換する.
            if resume_info not in [None, "None", ""]:
                resume_info = codecs.decode(resume_info,'hex').decode().encode("latin-1")
                lp("resume_info:" + str(resume_info))

            # 転送元ファイルハンドルを取得する.
            self.reader = get_handle(url, self.filesize_already_transferred[listnum], self.urllist, resume_info)

            lp("transfer info[url]:" + str(url))
            lp("transfer info[offset]:" + str(self.filesize_already_transferred[listnum]))
            lp("transfer info[urllist]:" + str(self.urllist))
            if self.reader and self._get_total_transferred_byte() > 0:
                lp('resuming: current file size: %d' % self._get_total_transferred_byte())

    # 進捗状況更新処理.
    #  @param self オブジェクトポインタ.
    #  @param force True:強制更新 / False:非強制更新.
    #  @return なし.
    def __report_transferred_status(self, force):
        # Update status, based on what we've just sent.
        if self.total_size > 0:
            # 全体進捗率を取得する.
            percent = int(self._get_total_transferred_byte() * 100 / self.total_size)

            # 強制更新指示があるか、進捗率が変化している場合.
            if force or percent != self.last_percent_complete:
                # 現在時刻を取得する.
                update_time = time.time()

                # 強制更新指示があるか、前回より1秒以上経過している場合.
                if force or update_time - self.updated_time > 1:
                    # データベース上の転送ファイル毎の転送済サイズを更新する.
                    self.update_transferred_bytes(self.filesize_already_transferred)

                    self.last_percent_complete = percent
                    self.updated_time = update_time

    # 転送状況更新処理.
    #  @param self オブジェクトポインタ.
    #  @param byte_count 転送データサイズ.
    #  @param listnum 転送元ファイルインデックス.
    #  @return なし.
    def _update_transferred_status(self, byte_count, listnum):
        # Add the latest upload amount into our file offset and the total transfer of the job, then send update.
        # 当該ファイルの転送済データサイズを更新する.
        self.filesize_already_transferred[listnum] += byte_count

        # 進捗状況を更新する.
        self.__report_transferred_status(False)

    ## 中止要求処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def stop(self):
        lp("stopping transfer job")
        self.stopreq = True

    ## 転送開始仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    # Interface part to override if needing to
    def _start_transfer(self):
        pass

    ## 認証処理仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return True.
    def _auth(self):
        return True # May not need to override this.

    ## ファイル転送開始仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True.
    def _start_url(self, url):
        del url
        return True # May not need to override this.

    ## ファイル本体送信準備仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _prepare_to_send_file_body(self):
        """ Function to do final preparation for sending file """
        pass # Don't have to override if you don't want

    ## ファイル転送終了仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param completed_ok .
    #  @param listnum 転送元ファイルインデックス(未使用).
    #  @return True.
    def _end_url(self, url, completed_ok, listnum):
        del url, completed_ok
        return True # Don't have to override if you don't want

    ## 転送終了仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _end_transfer(self):
        pass

    ## データ転送仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param chunk 転送ブロック格納先ポインタ.
    #  @param listnum 転送元ファイルインデックス.
    #  @return 呼ばれた場合は例外を発生する.
    def _process_chunk(self, chunk, listnum):
        del chunk
        raise NotImplementedError("Need to override _process_chunk")

    ## ファイル読み出し転送処理
    #  @param self オブジェクトポインタ.
    #  @param listnum 転送元ファイルインデックス.
    #  @return True:正常終了 / False:異常終了.
    def _process_file_body(self, listnum):
        """ Default implementation to handle sending body. Override to coordinate sending yourself. """
        result = True

        # 256KByteずつ順次読み出す.
        for chunk in iter(lambda: self.reader.read(self.chunksize), b''):
            # 転送を実行し、エラーが発生した場合.
            if not chunk or len(chunk) == 0:
                break
            if not self._process_chunk(chunk, listnum):
                ep("transfer error 02: Process chunk failed")

                # 処理結果にFalseを設定する.
                result = False

                # ファイル読み出しループを抜ける.
                break

            # 中止要求を受信した場合.
            if self.stopreq:
                lp("Body sending cancelled")

                # ファイル読み出しループを抜ける.
                break

            # 転送状況を更新する.
            self._update_transferred_status(len(chunk), listnum)

            time.sleep(0)

        # 進捗状況を更新する.
        self.__report_transferred_status(True) # Want status bar to show end (update may have been throttled).

        # 処理結果を返す.
        return result

    ## 総転送済データサイズ取得処理.
    #  @param self オブジェクトポインタ.
    #  @return 総転送済データサイズ.
    def _get_total_transferred_byte(self):
        total_size = 0

        # ファイル毎の転送済データサイズを順次読み出し加算する.
        for fat in self.filesize_already_transferred:
            total_size += fat

        # 総転送済データサイズを返す.
        return total_size

    ## 転送元ファイルURLのリスト内インデックス取得処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param urllist 転送元ファイルURLリスト.
    #  @return 転送元ファイルURLのリスト内インデックス.
    def _get_url_listnum(self, url, urllist):
        # URLがUnicodeでない場合.
        if type(url) != str:
            lp("url type : " + str(type(url)))
            lp("change url type : str -> unicode")

            # Unicodeの文字列に変換する.
            url = url

        # 転送元ファイルURLのリスト内インデックスを返す.
        return urllist.index(url)
