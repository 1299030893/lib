# -*- coding: utf-8 -*-
from handle_base import *

# ----

## 本線転送のファイルハンドル取得.
#  @param self オブジェクトポインタ.
#  @param start_pos 転送開始位置.
#  @param path_list 転送ファイルリスト.
#  @param resume_info 再開情報.
#  @param from_mediapro ファイルの取得方式.
#  @return ファイルハンドル.
#  @detail from_mediaproは転送予定がなく、ファイルサイズのみを取得したい場合にTrueを指定
def get_handle_original_filereader(url, start_pos, path_list, resume_info, from_mediapro = False):
    handle = file_original_filereader(url, start_pos, path_list, resume_info, from_mediapro)
    return handle

## 本線転送ハンドルのクラス.
class file_original_filereader(handle_base):
    # 通信先ポート番号
    FILEREADER_PORT = 1714

## ----

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param url 転送ファイルのURL.
    #  @param start_pos 転送開始位置.
    #  @param path_list 転送ファイルのリスト.
    #  @param resume_info 再開情報.
    #  @param from_mediapro ファイルの取得方式.
    #  @return なし.
    def __init__(self, url, start_pos, path_list, resume_info, from_mediapro = False):
        _, _, self.media, self.path, _ = get_url_info(url)
        super(file_original_filereader, self).__init__(url, start_pos, path_list, resume_info, from_mediapro, self.FILEREADER_PORT)

    ## 転送準備要求.
    #  @param self オブジェクトポインタ.
    #  @param path_list 転送ファイルのリスト.
    #  @param resume_info 再開情報.
    #  @return なし.
    def exec_start_preparation(self, path_list, resume_info):
        # 送信データサイズをコマンドのサイズ（4byte)で初期化
        size_data = 4
        cut_path = "/" + self.media + self.path
        if type(cut_path) == str:
            cut_path = cut_path
        if isinstance(cut_path,str):
            cut_path = bytes(cut_path.encode())

        format = "!3I"
        format_index = 0 # formatのインデックス
        size_data_index = 3 # size_dataのインデックス
        send_data = [format, CMD_ORIGINAL_SEND_START_PREPARATION, self.HANDLE_INVALID, size_data]

        #path情報
        send_data[format_index] += "I" + str(len(cut_path)) + "s"
        send_data.extend([len(cut_path), cut_path])
        send_data[size_data_index] += len(cut_path)

        # resume情報/Offset
        send_data[format_index] += "Q"
        send_data.extend([self.offset])
        # resume情報のサイズ(8byte)
        size_offset = 8
        send_data[size_data_index] += size_offset

        self._sock_send(*send_data)

        try:
            # receve:command/handle/data size/command result
            cmd, self.handle, _, result = self._sock_recv("!4I")
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_ORIGINAL_RECV_START_PREPARATION or result != RESULT_OK:
            self.close()
            raise TransferHandleException(cmd, result)

    ## 転送開始要求.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_start_trans(self):
        self._sock_send("!3I", CMD_ORIGINAL_SEND_START_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
        try:
            # receve:command/handle/data size/command result/port number
            cmd, self.handle, _, result, local_port_data = self._sock_recv("!5I")
        except (socket.error, socket.timeout) as e:
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_ORIGINAL_RECV_START_TRANS or result != RESULT_OK:
            raise TransferHandleException(cmd, result)
        self.port_data = local_port_data

    ## 転送結果取得要求
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_inquire_trans(self):
        self._sock_send("!3I", CMD_ORIGINAL_SEND_INQUIRE_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
        try:
            # receve:command/handle/data size/command result/transfer result
            cmd, self.handle, _, result, transres = self._sock_recv("!5I")
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した or 転送結果が(失敗 and 転送データ送信エラーではない)
        if cmd != CMD_ORIGINAL_RECV_INQUIRE_TRANS or result != RESULT_OK or (transres != RESULT_OK and transres != TRANS_RES_SEND_ERROR):
            self.exec_end_trans()
            self._sock_close()
            raise TransferHandleException(cmd, result, transres)

    ## 転送終了要求
    #  @param self オブジェクトポインタ.
    #  @return なし
    def exec_end_trans(self):
        try:
            self._sock_send("!3I", CMD_ORIGINAL_SEND_END_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
            # receve:command/handle/data size/command result
            cmd, self.handle, _, result = self._sock_recv("!4I")
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_ORIGINAL_RECV_END_TRANS or result != RESULT_OK:
            self._sock_close()
            raise TransferHandleException(cmd, result)
