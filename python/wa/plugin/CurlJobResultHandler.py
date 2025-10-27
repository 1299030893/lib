import json
import pycurl
import io
import wa
from wa import db_factory, ep

## cUrl処理結果ハンドラクラス.
class CurlResultHandler(object):
    FIELD_ERRORDESC       = "error_description"
    FIELD_ERROR           = "error"

    STGNAME_RESULT        = "result"
    STGNAME_RESULT_MSG    = "result_message"

    STGVALUE_OK           = "OK"

    HTTP_PASSED           = 200
    HTTP_BAD_REQUEST      = 400
    HTTP_UNAUTHORIZED     = 401
    HTTP_FORBIDDEN        = 403
    HTTP_TIMEOUT          = 404
    HTTP_CONFLICT         = 409
    HTTP_INVALID_REQUEST  = 417
    HTTP_GENERAL_FAIL     = 500

    HTTP_RESPONSE_MSGS    = {
            200 : "OK",
            400 : "Bad Request",
            401 : "Unauthorized",
            403 : "Forbidden",
            404 : "URL Not Found",
            407 : "Proxy Authentication Required",
            409 : "Conflict",
            417 : "Invalid Request",
            500 : "Internal Server Error",
            503 : "Service Unavailable" }

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param curl cUrl.
    #  @return なし.
    def __init__(self, curl):
        self.buffer = io.BytesIO()
        self.response = self.STGVALUE_OK
        self.response_message = self.STGVALUE_OK
        self.response_title = self.STGVALUE_OK
        self.response_code = self.HTTP_PASSED
        curl.setopt(pycurl.WRITEFUNCTION, self.write)
        self.passed = True

    ## 処理結果文字列書き込み処理.
    #  @param self オブジェクトポインタ.
    #  @param content 処理結果文字列.
    #  @return 文字列バッファに書き込み結果.
    def write(self, content):
        # 文字列バッファを更新する.
        self.__flush()

        # 文字列バッファに書き込む.
        return self.buffer.write(content)

    ## 文字列バッファの更新処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __flush(self):
        # cStringIOインスタンスを生成する.
        self.buffer = io.BytesIO()

    ## 処理結果文字列文字列取得処理.
    #  @param self オブジェクトポインタ.
    #  @return 文字列.
    def getvalue(self):
        # 書き込まれた処理結果文字列を取得する.
        return self.buffer.getvalue()

    ## HTTP応答のデコード処理.
    #  @param self オブジェクトポインタ.
    #  @param curl cUrl.
    #  @return なし.
    def decode_http_response(self, curl):
        self.response_code = int(curl.getinfo(pycurl.HTTP_CODE))
        self.response = self.HTTP_RESPONSE_MSGS.get(self.response_code, str(self.response_code))
        self.passed = self.response_code == self.HTTP_PASSED
        if not self.passed:
            self.response_message = ""
            try:
                val = self.getvalue()
                val = val.translate(None, b"\r\n")
                json_data = json.loads(val)
                self.response_message = json_data.get(self.FIELD_ERRORDESC, "")
                self.response_title = json_data.get(self.FIELD_ERROR, "")
            except ValueError:
                pass

    ## ジョブ処理結果のデータベース更新処理.
    #  @param self オブジェクトポインタ.
    #  @param job ジョブ情報.
    #  @param response 処理結果.
    #  @param message 詳細処理結果.
    #  @return True:正常終了 / False:異常終了.
    def set_upload_job_result(self, job, response, message):
        try:
            job_id = job.job_id

            # May not have associated job, so nothing to do.
            if job_id == None:
                return

            setting = job.transfer_setting
            setting[self.STGNAME_RESULT] = self.response if response == None else response
            setting[self.STGNAME_RESULT_MSG] = self.response_message if message == None else message
            json_str = json.dumps(setting)

            sql = "update transfer_jobs set transfer_setting_json = ? where id = ?"

            # データベースを取得する.
            dbase = db_factory()

            # sqlに記述したSQLコマンドを実行し、データベースにジョブ処理結果を書き込む.
            _ = dbase.execute(sql, (json_str, int(job_id)))

            # データベースを更新する.
            dbase.commit()

            # データベースをクローズする.
            dbase.close()

            # True(正常終了)を返す.
            return True
        except Exception:
            ep("Can't write job results to database")

        # False(異常終了)を返す.
        return False


## ジョブ処理結果ハンドラクラス.
class JobResultHandler(object):
    STGVALUE_NG           = "NG"
    STGVALUE_TIMED_OUT    = "TIMED_OUT"

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param job ジョブ情報.
    #  @param operation_name 操作名.
    #  @return なし.
    def __init__(self, job, operation_name):
        self.job = job # Job has 'job_id', 'transfer_settings', 'curl'.
        self.curl = job.curl
        self.buffer_handler = CurlResultHandler(self.curl)
        self.curl.setopt(pycurl.FAILONERROR, False) # Handle error handling ourselves
        self.operation_name = operation_name
        self.passed = True
        self.response_code = CurlResultHandler.HTTP_PASSED
        self.response = ""
        self.response_message = ""
        self.response_title = ""

    ## cUrl処理結果取得処理.
    #  @param self オブジェクトポインタ.
    #  @return cUrl処理結果.
    def getvalue(self):
        return self.buffer_handler.getvalue()

    #===================================================================================================================
    # Context manager protocol functions, to allow 'with' usage.
    #===================================================================================================================
    ## ジョブ処理結果取得処理.
    #  @param self オブジェクトポインタ.
    #  @return ジョブ処理結果.
    def __enter__(self):
        return self # Allows usage with the 'as' part of 'with () as'.

    ## ジョブ処理結果取得処理.
    #  @param self オブジェクトポインタ.
    #  @param exc_type cUrlタイプ.
    #  @param value エラー情報.
    #  @param traceback 未使用.
    #  @return True.
    def __exit__(self, exc_type, value, traceback):
        # Function called at end of 'with' block or upon exception.
        self.curl.setopt(pycurl.FAILONERROR, True)
        if exc_type is pycurl.error:
            errno, errstr = value
            if errno == pycurl.E_OPERATION_TIMEOUTED:
                self.response = self.STGVALUE_TIMED_OUT
                self.response_code = CurlResultHandler.HTTP_TIMEOUT
            else:
                self.reponse = self.STGVALUE_NG
                self.response_code = CurlResultHandler.HTTP_GENERAL_FAIL
            self.response_message = errstr
            self.passed = False
        elif exc_type != None:
            self.response = self.STGVALUE_NG
            self.response_code = CurlResultHandler.HTTP_GENERAL_FAIL
            self.response_message = str(value)
            self.passed = False
        else:
            # Not an exception. Handle response in our written block.
            self.buffer_handler.decode_http_response(self.curl)
            self.passed = self.buffer_handler.passed
            self.response_code = self.buffer_handler.response_code
            self.response = self.buffer_handler.response
            self.response_title = self.buffer_handler.response_title
            self.response_message = self.buffer_handler.response_message
        if not self.passed:
            self.response_message = "failed when %s [%s - %s (%s)]" % (self.operation_name,
                                                  self.response, self.response_title, self.response_message)
            ep(self.response_message)
            # Comment the next line out to stop writing job errors/messages to database
            self.buffer_handler.set_upload_job_result(self.job, self.response, self.response_message)
        return True

## データ制御クラス.
class ChunkWrapper(object):
    """ Class to wrap a large chunk of bytes, with pycurl compatible read function.
        Allows multiple smaller reads up to end.

    """
    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param chunk データブロック.
    #  @return なし.
    def __init__(self, chunk):
        """ Simple constructor, taking chunk of bytes"""
        self.chunk = bytes(chunk)
        self.last_read = 0

    ## データサイズ取得処理.
    #  @param self オブジェクトポインタ.
    #  @return データサイズ.
    def get_size(self):
        """ Returns overall length of wrapped chunk"""
        return len(self.chunk)

    ## データ読み出し処理.
    #  @param self オブジェクトポインタ.
    #  @param size 読み出しサイズ.
    #  @return 指定サイズ分読み出したデータ.
    def read(self, size):
        """ Reads part of the chunk, advancing internal offset."""
        res = self.chunk[self.last_read : self.last_read + size]
        self.last_read = self.last_read + size
        return res
