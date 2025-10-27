# -*- coding: utf-8 -*-
import os
import io
import json
import subprocess

import handle_direct
from handle_base import *

## 本線トリム転送のファイルハンドル取得.
#  @param self オブジェクトポインタ.
#  @param start_pos 転送開始位置.
#  @param path_list 転送ファイルリスト.
#  @param resume_info 再開情報.
#  @param from_mediapro ファイルの取得方式.
#  @return ファイルハンドル.
#  @detail from_mediaproは転送予定がなく、ファイルサイズのみを取得したい場合にTrueを指定
def get_handle_partial_nettrim(url, start_pos, path_list, resume_info, from_mediapro = False):
    handle = file_partial_nettrim(url, start_pos, path_list, resume_info, from_mediapro)
    return handle

## 本線トリム転送ハンドルのクラス.
class file_partial_nettrim(handle_base):
    # 通信先ポート番号
    NETTRIM_PORT = 1714

    # 本線MEDIAPRO.XML取得用アクセスタイムアウト(s)
    TIMEOUT_GET_MEDIAPRO = 10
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
        _, _, self.media, self.path, self.qparams = get_url_info_of_decode_url(url)
        super(file_partial_nettrim, self).__init__(url, start_pos, path_list, resume_info, from_mediapro, self.NETTRIM_PORT)

    ## 転送準備要求.
    #  @param self オブジェクトポインタ.
    #  @param path_list 転送ファイルのリスト.
    #  @param resume_info 再開情報.
    #  @return なし.
    def exec_start_preparation(self, path_list, resume_info):
        inframe = int(self.qparams["inFrame"])
        outframe = int(self.qparams["outFrame"])

        size_entry_clip_info_cnt = 4 * 1                            #登録クリップ情報数のサイズ(1clip only)
        size_entry_path_cnt      = 4 * 1                            #登録path数のサイズ(1clip only)
        size_transfer_path_num   = 4 * 1                            #転送path番号のサイズ(1clip only)
        size_in                  = 4 * 1                            #トリムのIN情報のサイズ(1clip only)
        size_out                 = 4 * 1                            #トリムのOUT情報のサイズ(1clip only)
        size_umid_length    = 4                                     #UMIDレングスのサイズ
        size_umid           = len(self.qparams["umid"])             #UMIDのサイズ
        size_video_type_length = 4                                  #VideoTypeレングスのサイズ
        size_video_type     = len(str(self.qparams["videoType"]))   #VideoTypeのサイズ
        size_path_list      = 0                                     #転送ファイルリストのサイズ初期化

        # 転送ファイルリストのサイズの算出
        for path in path_list:
            size_path_list += 4
            _, _, local_media, local_path, _ = get_url_info(path)
            cut_path = "/" + local_media + local_path
            if type(cut_path) == str:
                size_path_list += len(cut_path.encode())
            else:
                size_path_list += len(cut_path)
        size_offset           = 8  #resume情報のOffsetサイズ
        size_resume_info_size = 4  #resume情報のバイナリデータサイズ情報のサイズ
        size_resume_info      = 0  #resume情報のバイナリデータサイズの初期化

        # resume情報がある場合、resume情報のバイナリデータサイズを取得
        if resume_info is not None and resume_info != "None":
            size_resume_info    = len(resume_info)
        size_data = size_entry_clip_info_cnt \
            + size_entry_path_cnt \
            + size_transfer_path_num \
            + size_in \
            + size_out \
            + size_umid_length \
            + size_umid \
            + size_video_type_length \
            + size_video_type \
            + size_path_list \
            + size_offset \
            + size_resume_info_size \
            + size_resume_info

        entry_clip_cnt = 1    #1clip only
        entry_path = len(path_list)

        str_pos = 0
        clipname = self.path
        # ディレクトリを除いたクリップ名の取得
        for i in range(0, 2):
            str_pos  = clipname.find('/') + 1
            clipname = clipname[str_pos:]

        # 登録path番号（0:MXF, 1:XML)
        transfer_path_num = 0
        # 転送ファイルの種類(登録番号path番号)を特定
        for path in path_list:
            _, _, _, local_path, _ = get_url_info(path)

            pos = local_path.rfind("/")
            cut_path = local_path[pos + 1:]
            if type(cut_path) == str:
                cut_path = cut_path
            if type(clipname) == str:
                clipname = clipname
            
            if cut_path == clipname:
                break
            transfer_path_num += 1

        umid_length = len(self.qparams["umid"])
        umid = self.qparams["umid"]
        video_type_length = len(str(self.qparams["videoType"]))
        video_type = str(self.qparams["videoType"])

        format = "!9I" + str(size_umid) + "sI" + str(size_video_type) + "s"
        if isinstance(umid,str):
            umid = bytes(umid.encode())
        if isinstance(video_type,str):
            video_type = bytes(video_type.encode())
        self._sock_send(format
            , CMD_TRIM_SEND_START_PREPARATION
            , self.HANDLE_INVALID
            , size_data
            , entry_clip_cnt
            , entry_path
            , transfer_path_num
            , inframe
            , outframe
            , umid_length
            , umid
            , video_type_length
            , video_type)

        # 転送ファイル情報（pathサイズとpath名）を送信
        for path in path_list:
            _, _, local_media, local_path, _ = get_url_info(path)
            cut_path = "/" + local_media + local_path
            if type(cut_path) == str:
                cut_path = cut_path
            if isinstance(cut_path,str):
                cut_path = bytes(cut_path.encode())
            format = "!I" + str(len(cut_path)) + "s"
            self._sock_send(format, len(cut_path), cut_path)

        # resume情報がない場合
        if resume_info is None or resume_info == "None":
            self._sock_send("!QI", self.offset, 0)
        # resume情報がある場合
        else:
            self._sock_send("!QI", self.offset, len(resume_info))
            if isinstance(resume_info,str):
                resume_info = bytes(resume_info.encode())
            format = "!" + str(len(resume_info)) + "s"
            self._sock_send(format, resume_info)

        try:
            # receve:command/handle/data size/command result/transfer file size/resume data size
            cmd, self.handle, _, result, local_filesize, size_resum = self._sock_recv("!4IQI")
            if size_resum != self.WITHOUT_DATA:
                format = "!" + str(size_resum) + "b"
                # receve:resume data
                self.resume_info = self._sock_recv(format, True)
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_TRIM_RECV_START_PREPARATION or result != RESULT_OK:
            self.close()
            raise TransferHandleException(cmd, result)
        self.filesize = local_filesize

    ## 転送開始要求.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_start_trans(self):
        self._sock_send("!3I", CMD_TRIM_SEND_START_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
        try:
            # receve:command/handle/data size/command result
            cmd, self.handle, _, result = self._sock_recv("!4I")
            # receve:port number
            local_port_data = self._sock_recv("!I")
        except (socket.error, socket.timeout) as e:
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_TRIM_RECV_START_TRANS or result != RESULT_OK:
            raise TransferHandleException(cmd, result)
        self.port_data = local_port_data[0]

    ## 転送結果取得要求
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_inquire_trans(self):
        self._sock_send("!3I", CMD_TRIM_SEND_INQUIRE_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
        try:
            # receve:command/handle/data size/command result
            cmd, self.handle, _, result = self._sock_recv("!4I")
            # receve:transfer result
            transres, = self._sock_recv("!I")
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_TRIM_RECV_INQUIRE_TRANS or result != RESULT_OK or (transres != RESULT_OK and transres != TRANS_RES_SEND_ERROR):
            self.exec_end_trans()
            self._sock_close()
            raise TransferHandleException(cmd, result, transres)

    ## 転送終了要求
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def exec_end_trans(self):
        try:
            self._sock_send("!3I", CMD_TRIM_SEND_END_TRANS, self.HANDLE_INVALID, self.WITHOUT_DATA)
            # receve:command/handle/data size/command result
            cmd, self.handle, _, result = self._sock_recv("!4I")
        except (socket.error, socket.timeout) as e:
            self._sock_close()
            raise e
        # 送信コマンドに対する応答コマンドではない or コマンド実行失敗した
        if cmd != CMD_TRIM_RECV_END_TRANS or result != RESULT_OK:
            self._sock_close()
            raise TransferHandleException(cmd, result)

    ## 再開情報の取得.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def get_resume_info(self):
        return self.resume_info

    ## 転送ファイルのサイズ取得
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def size(self):
        trimsize = 0
        # ファイル転送を行っていない場合のファイルサイズ取得時
        if self.from_mediapro:
            try:
                arr = [item[1] for item in list(self.handle.headers.items()) if str.lower(item[0]) == "content-length"]
                filesize = int(arr[0])
                trim_frame = int(self.qparams["outFrame"]) - int(self.qparams["inFrame"])
                sql = ""
                # 転送元メディアがAスロットの場合
                if self.media in ("A"):
                    sql = "select value from properties where key = \'Storage.Media.MediaProfileUrl#extslota-0\'"
                # 転送元メディアがBスロットの場合
                else:
                    sql = "select value from properties where key = \'Storage.Media.MediaProfileUrl#extslotb-0\'"
                db = db_factory()
                camMediaproPath = db.execute(sql).fetchall()[0][0]
                db.close()
                # 転送元メディアがAスロットの場合
                if self.media in ("A"):
                    slotpos = camMediaproPath.find("/A")
                # 転送元メディアがBスロットの場合
                else:
                    slotpos = camMediaproPath.find("/B")
                cut_path = camMediaproPath[slotpos:]
                xml_url = "http://" + get_hostname_cam() + cut_path
                request = urllib.request.Request(xml_url)
                header_str = base64.b64encode(("%s:%s" % get_credential_cam()).encode()).decode()
                request.add_header("Authorization", "Basic %s" % header_str)
                op = urllib.request.urlopen(url=request, timeout=self.TIMEOUT_GET_MEDIAPRO)
                tree = ET.parse(op)
                ET.register_namespace('', 'http://xmlns.sony.net/pro/metadata/mediaprofile')
                root = tree.getroot()
                contents = root.find(".//{http://xmlns.sony.net/pro/metadata/mediaprofile}Contents")
                local_path = self.path
                if type(local_path) == str:
                    local_path = local_path
                self_url = "." + local_path[local_path.rfind('/Clip/'):]
                cond_str = ".//{http://xmlns.sony.net/pro/metadata/mediaprofile}Material[@uri='" + self_url  + "']"
                material = contents.find(cond_str)
                dur = int(material.get('dur'))
                all_frame = dur
                trimsize = int(filesize * trim_frame / all_frame)
            except Exception as e:
                ep("failed in the calculation trim files")
        else:
            trimsize = self.filesize

        return trimsize
