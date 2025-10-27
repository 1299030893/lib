# worker bases
from wa.util import lp, ep, db_factory, ep_filter_base__init__setting

import sys
import threading
import json
import os
import urllib.request, urllib.parse, urllib.error

STATUS_WAITING = 0
STATUS_TRANSFERRING = 100
STATUS_COMPLETE = 200
STATUS_ABORTED = 300
STATUS_ERROR = 400
STATUS_ERROR_AUTH = 401
STATUS_ERROR_CAPACITY = 402
STATUS_ERROR_NOFILE = 403
STATUS_ERROR_CERTIFICATION = 404

# 例外メッセージ(転送元ファイルへのアクセス失敗).
#   ⇒  処理の中で自発的に発生させる例外のメッセージ.
# 　　  [FTP] Proxyクリップのファイルハンドル取得の失敗が該当する. 
# 　　  [Ci ] Proxyクリップのサイズ取得とファイルハンドル取得の失敗が該当する. 
EXCEPT_MSG_FAILED_ACCESS_SOURCE = "Failed to access source"

# 例外メッセージ(転送元ファイルのファイルハンドル取得失敗).
#   ⇒  util.pyのget_size/get_handle、ファイルハンドルを使用した送信データ取得における標準ライブラリで発生する例外のメッセージ.
# 　　  [FTP/Ci] 本線クリップのサイズ取得とファイルハンドル取得の失敗が該当する.
EXCEPT_MSG_FAILED_HTTP_GET_FILE_HANDLE = "HTTP Error 404: Not Found"

# 例外メッセージ(送信データの取得失敗).
#   ⇒  ファイルハンドルを使用した送信データ取得における標準ライブラリで発生する例外のメッセージ.
# 　　  [FTP/Ci] Proxyクリップのファイルハンドル取得の失敗が該当する. 
EXCEPT_MSG_FAILED_GET_SEND_DATA = "[Errno 2] No such file or directory"

# ファイルアクセスエラーに判定される例外メッセージリスト.
ERR_CATEGORY_NO_FILE_BY_EXCEPT_MSGS = (EXCEPT_MSG_FAILED_ACCESS_SOURCE, \
                                        EXCEPT_MSG_FAILED_HTTP_GET_FILE_HANDLE, \
                                        EXCEPT_MSG_FAILED_GET_SEND_DATA)

## SQLステータス検索用文字列生成処理.
#  @param prefixes プリフィックス.
#  @return ステータス検索用文字列.
def gen_finder_sql_where(prefixes):
    # 指定されたプリフィックスリストから順次読み出す.
    for i, prefix in enumerate(prefixes):
        # プリフィックスの先頭に"STATUS_"を付加する.
        prefixes[i] = "STATUS_" + prefix.upper()

    codes = []

    # グローバル変数を順次読み込む.
    for g in globals():
        # 指定されたプリフィックスリストから順次読み出す.
        for prefix in prefixes:
            # 読み出したグローバル変数名と読み出したプリフィックス文字列を先頭から照合して一致した場合.
            if(g.startswith(prefix)):
                ns = sys.modules[__name__]
                codes.append(getattr(ns, g))
    
    return "status in (" + ",".join(str(code) for code in codes) + ")"

## URLからのファイル名切り出し処理.
#  @param url 処理対象URL.
#  @return URLから切り出したファイル名.
def url2filename(url):
    qpos = url.rfind("?")
    if qpos == -1:
        spos = url.rfind("/")
        return url[spos+1:]
    else:
        params = {}
        _, ext = os.path.splitext(url[:qpos]);
        for assoc in url[qpos+1:].split("&"):
            epos = assoc.find("=")
            if epos == -1:
                continue
            k = assoc[:epos]
            v = assoc[epos+1:]
            params[k] = urllib.parse.unquote(v)
        
        if "destClipName" in params and params["destClipName"] != "":
            if ext.lower() == ".xml":
                return params["destClipName"] + "M01" + ext
            else:
                return params["destClipName"] +  ext
        else:
            return url2filename(url[:qpos])

## 転送処理基底クラス.
class transfer_worker_minimum(threading.Thread):
    ## デフォルト転送先設定取得処理.
    #  @return なし.
    @staticmethod
    def get_default_transfer_setting():
        return {}

    ## 準備完了確認処理.
    #  @param id 未使用.
    #  @return なし.
    @staticmethod
    def is_ready(id):
        return True

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param manager 生成元クラス.
    #  @param upload_setting 転送設定.
    #  @param transfer_setting 転送先設定.
    #  @param urllist 転送元ファイルURLリスト.
    #  @return なし.
    def __init__(self, manager, upload_setting, transfer_setting, urllist):
        threading.Thread.__init__(self)
        self.__manager = manager
        self.upload_setting = upload_setting
        self.transfer_setting = transfer_setting
        self.urllist = urllist
        self.chunksize = 256*1024
        self.stopreq = False
        self.before_transfer_status = manager.before_transfer_status

        ep_filter_base__init__setting(self.upload_setting)
        ep_filter_base__init__setting(self.transfer_setting)

    ## 転送実行処理仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def run(self):
        ep("!NEED OVERRIDE!")
        pass

    ## 中止要求処理仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def stop(self):
        ep("!NEED OVERRIDE!")
        pass

    ## データベース上の転送状態更新処理.
    #  @param self オブジェクトポインタ.
    #  @param new_status 転送状態.
    #  @param do_notify モニタスレッド通知フラグ(True:通知 / False:非通知).
    #  @return なし.
    def update_status(self, new_status, do_notify = True):
        self.__manager.worker_update_status(new_status, do_notify)

    ## データベース上の進捗率更新処理.
    #  @param self オブジェクトポインタ.
    #  @param new_percentage 進捗率.
    #  @param do_notify モニタスレッド通知フラグ(True:通知 / False:非通知).
    #  @return なし.
    def update_percentage(self, new_percentage, do_notify = True):
        self.__manager.worker_update_percentage(new_percentage, do_notify)

    ## データベース上の再開情報更新処理.
    #  @param self オブジェクトポインタ.
    #  @param new_resume_info 再開情報.
    #  @param do_notify モニタスレッド通知フラグ(True:通知 / False:非通知).
    #  @return なし.
    def update_resume_info(self, new_resume_info, do_notify = True):
        self.__manager.worker_update_resume_info(new_resume_info, do_notify)

    ## データベース上の転送元ファイル毎の転送済サイズ更新処理.
    #  @param self オブジェクトポインタ.
    #  @param new_transferred_bytes 転送元ファイル毎の転送済サイズ.
    #  @param do_notify モニタスレッド通知フラグ(True:通知 / False:非通知).
    #  @return なし.
    def update_transferred_bytes(self, new_transferred_bytes, do_notify = True):
        self.__manager.worker_update_transferred_bytes(new_transferred_bytes, do_notify)

    ## 転送元ファイル毎の進捗情報更新処理.
    #  @param self オブジェクトポインタ.
    #  @param new_transferred_bytes_list 転送元ファイル毎の転送済サイズリスト.
    #  @param do_notify モニタスレッド通知フラグ(True:通知 / False:非通知).
    #  @return なし.
    def update_progress_info(self, new_transferred_bytes_list, do_notify = True):
        self.__manager.worker_update_progress_info(new_transferred_bytes_list, do_notify)

    ## 進捗管理ファイルから転送対象Job情報を削除.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def remove_progress_info(self):
        self.__manager.worker_remove_progress_info()

    ## 総転送サイズ管理ファイルから転送対象Job情報を削除.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def remove_transferred_total_bytes(self):
        self.__manager.worker_remove_transferred_total_bytes()

    ## 転送対象の総転送サイズ情報をリセット.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def reset_total_bytes_info(self):
        self.__manager.worker_reset_total_bytes_info()

    ## 進捗情報管理ファイル内における転送対象JobIDの存在確認
    #  @param self オブジェクトポインタ.
    #  @return True:転送対象JobIDがある, False:転送対象JobIDがない.
    def transfer_jobid_in_progressinfo(self):
        return self.__manager.worker_transfer_jobid_in_progressinfo()

    ## 転送元ファイル毎の転送済サイズリストを取得
    #  @param self オブジェクトポインタ.
    #  @return 転送元ファイル毎の転送済サイズリスト
    def get_transferred_bytes_list(self):
        return self.__manager.worker_get_transferred_bytes_list()

    ## アクセスログを保存.
    #  @param self オブジェクトポインタ.
    #  @param log_id アクセスログID.
    #  @param add_data 追加データ(バイト列).
    #  @param date_log_id WM保存日時のアクセスログID.
    #  @return なし
    def send_access_log_ftp(self, log_id: int, add_data: bytes = None, date_log_id: int = None):
        self.__manager._access_log_sender.send_access_log(log_id, add_data, date_log_id)

    ## 前回ステータスを成功で更新する.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def set_before_transfer_status_success(self):
        self.before_transfer_status = STATUS_COMPLETE
        self.__manager.update_before_transfer_status(STATUS_COMPLETE)

    ## 前回ステータスを失敗で更新する.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def set_before_transfer_status_error(self):
        self.before_transfer_status = STATUS_ERROR
        self.__manager.update_before_transfer_status(STATUS_ERROR)

## 転送先設定編集処理基底クラス.
class transfer_setting_editor_base(object):
    ## 認証要求処理.
    #  @param self オブジェクトポインタ.
    #  @param id 設定ID.
    #  @param username ユーザ名.
    #  @param password パスワード.
    #  @return True.
    def on_auth_request(self, id, username, password):
        """ Callback function of wa.plugin.sendAuthRequest() 

        Args:
            id:int The ID of setting.
            username:str Username.
            password:str Password.

        Returns:
            True: If authentication successed.
            False: If authentication failed.

        """ 
        ep("!!! NEED OVERRIDE !!!");
        # get upload setting
        # auth proc
        # set upload setting
        return True
        pass

    ## 転送設定のデータベースからの取得処理.
    #  @param self オブジェクトポインタ.
    #  @param id 設定ID.
    #  @return 転送設定(エラー時は空白).
    def get_upload_setting(self, id):
        """ Returns setting data for id

        Args:
            id:int The ID of setting

        Returns:
            dict: setting data for id
            empty dict: id did not exist in DB.

        """
        sql = "select upload_setting_json from upload_settings where id = ?"

        # データベースを取得する.
        db = db_factory()

        # sqlに記述したSQLコマンドを実行する.
        data = db.execute(sql, (int(id),)).fetchall()

        # データベースをクローズする.
        db.close()

        if len(data) != 0 and len(data[0]) != 0:
            ret = {}
            try:
                ret = json.loads(data[0][0])
            except:
                pass
            return ret
        else:
            return {}

    ## 転送設定のデータベースへの設定処理.
    #  @param self オブジェクトポインタ.
    #  @param id 設定ID.
    #  @param setting 転送設定.
    #  @return True:正常終了 / False:異常終了.
    def set_upload_setting(self, id, setting):
        """ Updates setting data for id

        Args:
            id: The ID of setting
            setting: Updated setting data for ID

        Returns:
            None

        """
        try:
            json_str = json.dumps(setting);
            sql = "update upload_settings set upload_setting_json = ? where id = ?"

            # データベースを取得する.
            db = db_factory()

            # sqlに記述したSQLコマンドを実行する.
            data = db.execute(sql, (json_str, int(id)))

            # データベースを更新する.
            db.commit()

            # データベースをクローズする.
            db.close()

            return True
        except:
            pass

        return False
