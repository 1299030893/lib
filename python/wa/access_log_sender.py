
import time
from util import lp

class AccessLogSender:
    """ EMMAにアクセスログ保存の情報を送信するクラス
    
    """

    def __init__(self, client):
        """ コンストラクタ

        Args:
            client: Client dispatcherとの通信を行うClientオブジェクト
        """
        self.client = client

    def send_access_log(self, log_id: int, add_data: bytes = None, date_log_id: int = None):
        """ EMMAにアクセスログ保存の情報を送信する
        
        Args:
            log_id: int 保存するログのID AccessLog_DB_1.00.xlsmで定義されているid value infoの値
            add_data: bytes AccessLogのAddDataとして保存する8バイトのデータ AddDataを設定しない場合は、Noneを指定または、パラメータを省略
            date_log_id: int 処理時刻を保存するログのID AccessLog_DB_1.00.xlsmで定義されているid value infoの値 処理時刻を保存しない場合は、Noneを指定または、パラメータを省略

        Raises:
            TypeError: add_dataが8バイトのbytes型でない場合

        Returns:
            None
        """
        # 送信パラメータ作成
        params = {}
        params["logID"] = str(log_id)
        if add_data is not None:
            # add_dataの型とサイズチェック
            if not isinstance(add_data, bytes) or len(add_data) != 8:
                raise TypeError("add_data must be 8 bytes long")
            params["dat"] = add_data.hex()
        if date_log_id is not None:
            # 処理時刻(UNIX時間)を送信パラメータに設定
            params["date"] = str(int(time.time()))
            lp(params["date"])
            params["dateLogID"] = str(date_log_id)
        keys = {"System.Access.Log": params}

        msg = {
            "msgid": self.client.get_msgid(),
            "method": "SVNS.notify.property.value.changed",
            "param": keys,
            "error": "NULL",
            "result": "NULL",
            "from": self.client.prefix,
            "to": "SVNS"
        }
        self.client.send(msg)
