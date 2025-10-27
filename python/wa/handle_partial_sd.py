# -*- coding: utf-8 -*-
import os
import io
import json
import subprocess

from log import lp, ep
import handle_direct
# ----

TRIM_PROG="/opt/wa/bin/trim.pyc"
WORK_DIR="/tmp"
PREFIX_NAME="partial_id_"
g_id = 0
# ----

## プロキシ転送のファイルハンドル取得.
#  @param self オブジェクトポインタ.
#  @param start_pos 転送開始位置.
#  @return ファイルハンドル.
def get_handle_partial_sd(url, start_pos):
    handle = file_partial_sd(url)
    handle.seek(start_pos)
    return handle

## プロキシトリム転送ハンドルのクラス.
class file_partial_sd(object):

    ## 転送ファイルのURLに宛先名を追加.
    #  @param self オブジェクトポインタ.
    #  @param url 転送ファイルの宛先名.
    #  @return 宛先名を追加した転送ファイルURL.
    def __add_dest_name(self, url):
        qpos = url.find("?")
        if qpos == -1:
            raise IOError("invalid url for partial upload")

        params = {}
        for assoc in url[qpos+1:].split("&"):
            k, v = assoc.split("=")
            params[k] = v

        params["destClipName"] = self.__name

        return url[0:qpos+1] + "&".join(
                [str(k) + "=" + str(v) for k, v in list(params.items())])

    ## トリム転送情報を読み込み.
    #  @param self オブジェクトポインタ.
    #  @return トリム転送情報.
    def __read_result(self):
        result =  json.loads(open(WORK_DIR + "/" + self.__name + ".txt", "r").read())
        if result["status"] != "success":
            raise IOError("trim result is not success")

        pos = 0
        for i in range(0, len(result["structure"])):
            result["structure"][i]["startPosSrc"] = int(result["structure"][i]["startPosSrc"])
            result["structure"][i]["size"] = int(result["structure"][i]["size"])
            result["structure"][i]["startPosDst"] = pos
            result["structure"][i]["filename"] = \
                result["structure"][i]["filename"]
            pos = pos + result["structure"][i]["size"]

        return result

    ## コンストラクタ.
    #  @param self オブジェクトポイント.
    #  @param url 転送ファイルのURL.
    #  @return なし.
    def __init__(self, url):
        global g_id
        g_id = g_id + 1
        self.__name = PREFIX_NAME + str(g_id)

        self.__pos = 0
        self.__strpos = 0
        self.__url = self.__add_dest_name(url)

        cwd = os.getcwd()
        os.chdir(WORK_DIR)
        ph = subprocess.Popen(["python", TRIM_PROG, self.__url])
        ph.communicate()
        os.chdir(cwd)

        if ph.returncode != 0:
            raise IOError("trim program returned code " + str(ph.returncode))

        result = self.__read_result()
        self.__structure = result["structure"]
        self.__fhassoc = {}

        self.closed = False

        super(file_partial_sd, self).__init__()

    ## デストラクタ.
    #  @param self オブジェクトポイント.
    #  @return なし.
    def __del__(self):
        if self.closed == False:
            self.close()

    ## 転送データの読み込み.
    #  @param self オブジェクトポインタ.
    #  @param info トリム転送ファイル情報.
    #  @param size 読み込みサイズ.
    #  @return なし.
    def __read(self, info, size):
        # open file if not opened
        if not self.__fhassoc.get(info["filename"]):
            if info["filename"][0] == "/":
                if info["filename"].startswith("/tmp"):
                    self.__fhassoc[info["filename"]] = io.open(info["filename"], "rb")
                else:
                    self.__fhassoc[info["filename"]] = handle_direct.open(info["filename"], "rb")
            else:
                self.__fhassoc[info["filename"]] = io.open(WORK_DIR + "/" + info["filename"], "rb")
        fh = self.__fhassoc[info["filename"]]

        # calc seek position and size
        progress = self.__pos - info["startPosDst"]
        offset = info["startPosSrc"] + progress
        fh.seek(offset, os.SEEK_SET)
        if size == -1 or size > info["size"]:
            size = info["size"]
        if size > info["size"] - progress:
            size = info["size"] - progress

        lp("%s from: 0x%08x-0x%08x pos: 0x%08x-0x%08x"
            % (info["filename"], offset, offset+size-1,self.__pos, self.__pos+size-1))
        """
        print "hexdump -s 0x%08x %s|head -n 1" % (offset, info["filename"])
        print "hexdump -s 0x%08x %s|head -n 1" % (self.__pos, "output.mp4")
        print "hexdump -s 0x%08x %s|head -n 1" % (offset+size-17, info["filename"])
        print "hexdump -s 0x%08x %s|head -n 1" % (self.__pos+size-17, "output.mp4")
        """

        # actual read
        ret = fh.read(size)
        # commented because directio.read only read to aligned byte
#        if len(ret) != size:
#            raise IOError("read result and requested size mismatch %d vs %d" % (len(ret), size))
        self.__pos = self.__pos + len(ret)

        return ret
    
    ## 転送データの読み込み.
    #  @param self オブジェクトポインタ.
    #  @param size 読み込みサイズ.
    #  @return なし.
    def read(self, size = -1):
        s = self.__structure
        for i in range(self.__strpos, len(s)):
            if self.__pos >= s[i]["startPosDst"]:
                if self.__pos < (s[i]["startPosDst"] + s[i]["size"]):
                    return self.__read(s[i], size)
            self.__strpos = i + 1
        return ""

    ## トリム転送情報ファイルのクローズ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def close(self):
        if self.closed == False:
            for fh in self.__fhassoc.values():
                fh.close()
            for entry in os.listdir(WORK_DIR):
                if entry.startswith(self.__name):
                    os.unlink(WORK_DIR + "/" + entry)
                    pass
            self.closed = True

    ## 転送開始位置の設定.
    #  @param self オブジェクトポインタ.
    #  @param offset. 転送開始位置.
    #  @param whence. 不明（使用されていない）.
    #  @return なし.
    def seek(self, offset, whence = os.SEEK_SET):
        # only supports SEEK_SET
        self.__pos = offset
        self.__strpos = 0
        pass

    ## ファイルサイズ取得.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def size(self):
        return sum([i["size"] for i in self.__structure])

# ----
