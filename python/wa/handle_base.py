# -*- coding: utf-8 -*-
import socket
import struct
import time
import urllib.request, urllib.error, urllib.parse
import base64
import xml.etree.ElementTree as ET

from log import lp, ep
from url import get_url_info, get_url_info_of_decode_url, get_credential_cam, get_hostname_cam
from database import *

# ----

#exception code
EXPT_NOT_DEFINITION   =   0
EXPT_LACK_RESOURCE    = 101
EXPT_SEQUENCE_ERR     = 102
EXPT_PARAMETER_ERR    = 103
EXPT_OTHER_ERR        = 104
EXPT_TRIMLIB_BUSY     = 105
EXPT_PROHIBITION_TRIM = 106
EXPT_BELOW_CTRL_VAL   = 107
EXPT_FILE_NOT_FOUND   = 108
EXPT_ERR_OFFSET       = 110
EXPT_TRANSFERRING     = 201
EXPT_TRANS_EXPT       = 202
EXPT_ABORTED          = 203
EXPT_TIMEOUT          = 204
EXPT_PROHIBITION_USE  = 205

#FileReader result code
RESULT_OK                      = 0x00000000
RESULT_LACK_RESOURCE           = 0xE0000001
RESULT_SEQUENCE_ERR            = 0xE0000002
RESULT_PARAMETER_ERR           = 0xE0000003
RESULT_OTHER_ERR               = 0xE000000f
RESULT_PROHIBITION_TRIM        = 0xE0010001
RESULT_TRIMLIB_BUSY            = 0xE0010002
RESULT_BELOW_CTRL_VAL          = 0xE0010003
RESULT_FILE_NOT_FOUND          = 0xE0010004
RESULT_ERR_OFFSET              = 0xE0010010

#FileReader transfer result code
TRANS_RES_TRANSFERRING         = 0xFFFFFFFF
TRANS_RES_TRANS_EXPT           = 0x00000001
TRANS_RES_ABORTED              = 0x00000002
TRANS_RES_TIMEOUT              = 0x00000003
TRANS_RES_SEND_ERROR           = 0x00000004
TRANS_RES_PROHIBITION_USE      = 0xFFFFFFFE

# Trim用CMD
CMD_TRIM_SEND_START_PREPARATION     = 0x00000001
CMD_TRIM_RECV_START_PREPARATION     = 0x80000001
CMD_TRIM_SEND_START_TRANS           = 0x00000002
CMD_TRIM_RECV_START_TRANS           = 0x80000002
CMD_TRIM_SEND_INQUIRE_TRANS         = 0x00000003
CMD_TRIM_RECV_INQUIRE_TRANS         = 0x80000003
CMD_TRIM_SEND_END_TRANS             = 0x00000004
CMD_TRIM_RECV_END_TRANS             = 0x80000004

# 本線用CMD
CMD_ORIGINAL_SEND_START_PREPARATION     = 0x00000007
CMD_ORIGINAL_RECV_START_PREPARATION     = 0x80000007
CMD_ORIGINAL_SEND_START_TRANS           = 0x00000008
CMD_ORIGINAL_RECV_START_TRANS           = 0x80000008
CMD_ORIGINAL_SEND_INQUIRE_TRANS         = 0x00000009
CMD_ORIGINAL_RECV_INQUIRE_TRANS         = 0x80000009
CMD_ORIGINAL_SEND_END_TRANS             = 0x0000000A
CMD_ORIGINAL_RECV_END_TRANS             = 0x8000000A
# ----

## 本線 or 本線トリム転送の例外処理クラス.
class TransferHandleException(Exception):
    cmd_err_dict = { RESULT_LACK_RESOURCE : EXPT_LACK_RESOURCE
        , RESULT_SEQUENCE_ERR     : EXPT_SEQUENCE_ERR
        , RESULT_PARAMETER_ERR    : EXPT_PARAMETER_ERR
        , RESULT_OTHER_ERR        : EXPT_OTHER_ERR
        , RESULT_PROHIBITION_TRIM : EXPT_PROHIBITION_TRIM
        , RESULT_TRIMLIB_BUSY     : EXPT_TRIMLIB_BUSY
        , RESULT_BELOW_CTRL_VAL   : EXPT_BELOW_CTRL_VAL
        , RESULT_FILE_NOT_FOUND   : EXPT_FILE_NOT_FOUND
        , RESULT_ERR_OFFSET       : EXPT_ERR_OFFSET }

    trns_err_dict = { TRANS_RES_TRANSFERRING : EXPT_TRANSFERRING
        , TRANS_RES_TRANS_EXPT   : EXPT_TRANS_EXPT
        , TRANS_RES_ABORTED      : EXPT_ABORTED
        , TRANS_RES_TIMEOUT      : EXPT_TIMEOUT
        , TRANS_RES_PROHIBITION_USE : EXPT_PROHIBITION_USE }

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param cmd 例外発生時の実行コマンド.
    #  @param cmd_res 実行コマンドの結果.
    #  @param trns_res 転送結果.
    #  @return なし.
    def __init__(self, cmd, cmd_res, trns_res = None):
        self.__cmd, self.__cmd_res, self.__trns_res = cmd, cmd_res, trns_res
        self.__ecode = self.check_exception(self.__cmd_res, self.__trns_res)

    ## 文字列表現の特殊メソッド.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __str__(self):
        message = "[Error]EXPT CODE:" + str(self.__ecode) + " / CMD:" + str(hex(self.__cmd)) + " / CMD RES:" + str(hex(self.__cmd_res))
        if self.__trns_res is not None:
            message += " / TRNS RES:" + str(hex(self.__trns_res))

        return message

    ## エラーコードの取得.
    #  @param self オブジェクトポインタ.
    #  @return エラーコード.
    def get(self):
        return self.__ecode

    ## エラー内容に一致するエラーコードの取得.
    #  @param self オブジェクトポインタ.
    #  @param cmd_res 実行コマンドの結果.
    #  @param trans_res 転送結果.
    #  @return エラーコード.
    def check_exception(self, cmd_res, trns_res = None):
        #command error
        cmd_err = self.cmd_err_dict.get(cmd_res, EXPT_NOT_DEFINITION)
        # コマンドエラーがあった場合
        if cmd_err is not EXPT_NOT_DEFINITION:
            return cmd_err
        # 転送エラーがない場合
        if trns_res is None:
            return EXPT_NOT_DEFINITION
        trns_err = self.trns_err_dict.get(trns_res, EXPT_NOT_DEFINITION)
        # 転送エラーが定義されている場合
        if trns_err is not EXPT_NOT_DEFINITION:
            return trns_err
        return EXPT_NOT_DEFINITION

# ----

## 本線 or 本線トリム転送ハンドルの基底クラス.
class handle_base(object):
    HANDLE_INVALID = 0
    WITHOUT_DATA   = 0

## ----

    ## コマンド用通信先へのデータ送信.
    #  @param self オブジェクトポインタ.
    #  @param *args 送信するデータ.
    #  @return なし
    def _sock_send(self, *args):
        lp(str(args))
        data = struct.pack(*args)
        if isinstance(data,bytes):
            self.sock.sendall(data)
            lp("send: " + str(data))
        elif isinstance(data,str):
            self.sock.sendall(data.encode())
            lp("send: " + data)

    ## コマンド用通信先からのデータ受信.
    #  @param self オブジェクトポインタ.
    #  @param fmt 受信するデータのstructフォーマット.
    #  @param resume 受信データが再開情報の場合はTrue指定.
    #  @return なし
    def _sock_recv(self, fmt, resume = False):
        size = struct.calcsize(fmt)
        data = self.sock.recv(size)
        lp("recv: " + str(data))

        # 指定したfmtのサイズを全受信するまでデータを取得
        while len(data) < size:
            data += self.sock.recv(size - len(data))
            lp("recv: " + str(data))

        # 再開転送情報を受信する場合
        if resume:
            return data
        else:
            return struct.unpack(fmt, data)

# ----

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param url 転送ファイルのURL.
    #  @param start_pos 転送開始位置.
    #  @param path_list 転送ファイルリスト.
    #  @param resume_info 再開情報.
    #  @param from_mediapro ファイルの取得方式.
    #  @param sock_port 接続先ポート番号.
    #  @return なし
    #  @detail from_mediaproは転送予定がなく、ファイルサイズのみを取得したい場合にTrueを指定
    def __init__(self, url, start_pos, path_list, resume_info, from_mediapro = False, sock_port = None):
        super(handle_base, self).__init__()

        self.handle = self.HANDLE_INVALID
        self.from_mediapro = from_mediapro
        self.url = url
        self.sock = None
        self.sock_trans = None
        self.filesize = 0
        self.offset = 0

        # 転送開始位置の指定がない場合
        if start_pos is not None:
            self.offset = start_pos
        self.path_list = path_list
        self.resume_info = resume_info

        # ファイル転送を行わず、ファイルサイズ取得のみの場合
        if self.from_mediapro:
            newurl = "http://" + get_hostname_cam() + \
                "/" + self.media + urllib.parse.quote(self.path, safe='~()*!.\'/')
            request = urllib.request.Request(newurl)
            # digest認証用情報作成
            (username, password) = get_credential_cam()
            pass_mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
            pass_mgr.add_password(realm=None, uri=newurl, user=username, passwd=password)
            auth_handler = urllib.request.HTTPDigestAuthHandler(pass_mgr)
            opener = urllib.request.build_opener(auth_handler)
            urllib.request.install_opener(opener)
            self.handle = urllib.request.urlopen(url=request, timeout=1)

        # ファイル転送を行う場合
        else:
            # snip
            if self.path.startswith("/./"):
                self.path = self.path[2:]
            # end snip

            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            lp("connecting to " + get_hostname_cam() + ":" + str(sock_port))
            self.sock.connect((get_hostname_cam(), sock_port))
            lp("connected")
            self.exec_start_preparation(path_list, resume_info)

    ## 転送準備要求.
    #  @param self オブジェクトポインタ.
    #  @param path_list 転送ファイルリスト.
    #  @param resume_info 再開情報.
    #  @return なし.
    def exec_start_preparation(self, path_list, resume_info):
        ep("!NEED OVERRIDE!")

    ## 転送開始要求.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_start_trans(self):
        ep("!NEED OVERRIDE!")

    ## 転送結果取得要求.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_inquire_trans(self):
        ep("!NEED OVERRIDE!")

    ## 転送終了要求.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_end_trans(self):
        ep("!NEED OVERRIDE!")

    ## 転送データの読み込み.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def read(self, size = -1):
        # ファイル転送を行わず、ファイルサイズ取得のみの場合
        if self.from_mediapro:
            return self.handle.read()
        # 転送データ通信用のソケットが未接続の場合
        if self.sock_trans is None:
            self.exec_start_trans()
            self.sock_trans = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock_trans.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            lp("connecting to " + get_hostname_cam() + ":" + str(self.port_data))
            self.sock_trans.connect((get_hostname_cam(), self.port_data))
            self.sock_trans.settimeout(30)
            lp("connected")
        # コマンド通信用と転送データ通信用のソケットが接続済みの場合
        if self.sock and self.sock_trans:
            format = "!" + str(size) + "b"
            size = struct.calcsize(format)
            return self.sock_trans.recv(size)

        return ""

    ## コマンド通信用のソケットをクローズ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _sock_close(self):
        # コマンド通信用のソケットが接続済みの場合、ソケットをクローズ
        if self.sock:
            try:
                self.sock.close()
                self.sock = None
                # ソケットをクローズできた場合
                if self.sock is None:
                    lp("closed connection for message communication to FileReader")
            except:
                ep("scoket for command seems already closed.")

    ## 転送データ通信用のソケットをクローズ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _sock_trans_close(self):
        # 転送データ通信用のソケットが接続済みの場合、ソケットをクローズ
        if self.sock_trans:
            try:
                self.sock_trans.close()
                self.sock_trans = None
                # ソケットをクローズできた場合
                if self.sock_trans is None:
                    lp("closed connection for data transfers from a camera")
            except:
                ep("socket for transfer seems already closed.")

    ## 転送ハンドルをクローズ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def close(self):
        # ファイル転送を行わず、ファイル転送サイズのみを取得した場合
        if self.from_mediapro:
            self.handle.close()
        # ファイル転送を行った場合
        else:
            # コマンド通信用ソケットとデータ通信用のソケットが接続済みの場合
            if self.sock and self.sock_trans:
                self._sock_trans_close()
                self.exec_inquire_trans()
            self.exec_end_trans()
            self._sock_close()

    ## 転送開始位置の設定.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def seek(self, offset, whence = os.SEEK_SET):
        self.offset = offset

    ## 転送ファイルのサイズ取得
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def size(self):
        filesize = 0
        # ファイル転送を行わず、ファイルサイズ取得のみの場合
        if self.from_mediapro:
            arr = [item[1] for item in self.handle.headers.items() if str.lower(item[0]) == "content-length"]
            filesize = int(arr[0])
        # ファイル転送を行っていた場合
        else:
            filesize = self.filesize

        return filesize
