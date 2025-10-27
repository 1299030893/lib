# -*- coding: utf-8 -*-

import signal
import sys
import os
import traceback
import urllib.request, urllib.parse, urllib.error
import urllib.request, urllib.error, urllib.parse
import platform
import re
import base64
import io
import socket
import time
import http.client

from log import lp, ep, ep_filter_base__init__setting, lp_filter_set_properties_msg, lp_filter__event_handler_thread_msg
from database import db_factory, locked_cur, db_tls_instance
from handle_partial import get_handle_partial_nettrim, file_partial_nettrim
from handle_partial_sd import get_handle_partial_sd, file_partial_sd
from pdw import connpool_ftp_instance, get_handle_pdw, get_handle_partial_pdw
from url import get_url_info, get_credential_cam, get_hostname_cam
from contextlib import closing
import handle_direct
from handle_original import get_handle_original_filereader, file_original_filereader

# ----

SD_ROOT = "/media/mmcblk1p1"
PXROOT_SYMLINK = "/tmp/PXROOT"
SHOULDER_MODELID_LIST = ["X500", "LYNX", "COUGAR", "OCELOT"]
SUPPORT_UPLOAD_HIGH_RATE_MODELS = ["LYNX", "COUGAR", "OCELOT"]
# 本線MEDIAPRO.XML取得用アクセスタイムアウト(s)
HTTPTIMEOUT_GET_MEDIAPRO = 10

# ----

## データサイズ取得処理.
#  @param url 転送元ファイルURL.
#  @param raise_exception 例外処理法フラグ(True:呼び元に通知する / False:関数内で閉じる).
#  @param path_list 転送元ファイルURLリスト.
#  @param resume_info 再開情報.
#  @param from_mediapro メディアプロフラグ(True:メディアプロ / False:非メディアプロ).
#  @return データサイズ.
def get_size(url, raise_exception=False, path_list = None, resume_info = None, from_mediapro = False):
    size = 0

    scheme, host, media, path, qparams = get_url_info(url)

     # リトライ有効/無効(初期値：有効)
    retry = True
    # 本線転送モード遷移/解除対象機種かを判定する
    if is_model_id(SHOULDER_MODELID_LIST):
        # リトライ無効に設定
        retry = False

    # PDWで本線ファイルにアクセスする場合(カメラのFTPサーバに接続)
    if scheme == "ftp":
        try:
            # 5x0 error may raise here
            size = connpool_ftp_instance.get_size(url)
        except Exception as e:
            ep(e)
            traceback.print_exc()
            if raise_exception:
                raise e
    # PDW以外で本線ファイルにアクセスする場合(httpリクエスト or TCP接続)
    else:
        # ファイルハンドルを取得する.
        handle = get_handle(url, None, path_list, resume_info, from_mediapro)

        # ファイルハンドルが取得できた場合.
        if handle:
            lp(handle)
            err_max = 6
            for err_cnt in range(err_max):
                try:
                    if isinstance(handle, urllib.request.addinfourl):
                        arr = [item[1] for item in list(handle.headers.items()) if str.lower(item[0]) == "content-length"]
                        try:
                            size = int(arr[0])
                        except Exception as e:
                            ep("content-length did not returned from server for url " + url)
                    elif isinstance(handle, http.client.HTTPResponse):
                        arr = [item[1] for item in list(handle.headers.items()) if str.lower(item[0]) == "content-length"]
                        try:
                            size = int(arr[0])
                        except Exception as e:
                            ep("Content-Length did not returned from server for url " + url)
                    elif isinstance(handle, io._io.BufferedReader):
                        # exception may be occured on get_handle() above
                        size = os.path.getsize(handle.name)
                    elif isinstance(handle, (handle_direct.directio.directio, file_partial_sd, file_partial_nettrim, file_original_filereader)):
                        size = handle.size()
                    else:
                        ep("invalid handle type" + str(handle));

                    break
                except Exception as e:
                    ep(e)
                    if media in ("A", "B"):
                        lp("access SxS error count:" + str(err_cnt))
                        # リトライエラーの場合
                        if not retry or err_cnt == err_max - 1:
                            # 例外をコール元に上げる
                            raise e
                        else:
                            # 100ms秒後にリトライする
                            time.sleep(0.1)
                    else:
                        break

            # ファイルハンドルをクローズする.
            handle.close()
        else:
            ep("cannot get handle for url " + url);

    lp("size for file " + path + " = " + str(size))
    return size

## ファイルハンドル取得処理.
#  @param url 転送元ファイルURL.
#  @param start_pos 読み出し開始位置.
#  @param path_list 転送元ファイルURLリスト.
#  @param resume_info 再開情報.
#  @param from_mediapro メディアプロフラグ(True:メディアプロ / False:非メディアプロ).
#  @return ファイルハンドル.
def get_handle(url, start_pos = None, path_list = None, resume_info = None, from_mediapro = False):
    handle = None
    scheme, host, media, path, qparams = get_url_info(url)
    is_trim = "inFrame" in qparams and "outFrame" in qparams
    
    if type(url) == str:
        url_encoded = url
    else:
        url_encoded = url

    # リトライ有効/無効(初期値：有効)
    retry = True
    # 本線転送モード遷移/解除対象機種かを判定する
    if is_model_id(SHOULDER_MODELID_LIST):
        # リトライ無効に設定
        lp("mode is in shoulder list, set retry false")
        retry = False

    if not isinstance(start_pos, int) or start_pos < 0:
        if start_pos != None:
            ep("start_pos set from " + str(start_pos) + " to 0 " + url_encoded)
        start_pos = 0

    if scheme == "file" and path:
        path = os.path.realpath(path)
        files = os.listdir(SD_ROOT)
        if "PRIVATE" in files and path.startswith(SD_ROOT + "/Private"):
            path = re.sub("^" + SD_ROOT + "/Private", SD_ROOT + "/PRIVATE", path)
        elif "Private" in files and path.startswith(SD_ROOT + "/PRIVATE"):
            path = re.sub("^" + SD_ROOT + "/PRIVATE", SD_ROOT + "/Private", path)

        if path.startswith(SD_ROOT) and os.path.exists(path):
            try:
                #handle = io.open(path, "rb")
                handle = handle_direct.open(path, "rb")
            except Exception as e:
                ep(e)

            if start_pos > 0:
                handle.seek(start_pos)

    elif scheme == "http" and media and path:
        if media == "SD":
            if is_trim:
                handle = get_handle_partial_sd(url, start_pos)
            else:
                handle = get_handle("file://" + PXROOT_SYMLINK + path, start_pos)

        elif media in ("A", "B"):
            socket.setdefaulttimeout(30)

            err_max = 6
            for err_cnt in range(err_max):
                try:
                    # snip for IBC2015 demo: only use class for nettrim when the target file is MXF
                    if is_trim:
                        handle = get_handle_partial_nettrim(url, start_pos, path_list, resume_info, from_mediapro)
                    # ファイル転送高速化対応機種(LYNX,COUGAR,OCELOT) の本線転送の場合
                    elif is_model_id(SUPPORT_UPLOAD_HIGH_RATE_MODELS):
                        handle = get_handle_original_filereader(url, start_pos, path_list, resume_info, from_mediapro)
                    else:
                        newurl = "http://" + get_hostname_cam() + \
                            "/" + media + urllib.parse.quote(path, safe='~()*!.\'/')
                        request = urllib.request.Request(newurl)
                        # digest認証用情報作成
                        (username, password) = get_credential_cam()
                        pass_mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
                        pass_mgr.add_password(realm=None, uri=newurl, user=username, passwd=password)
                        auth_handler = urllib.request.HTTPDigestAuthHandler(pass_mgr)
                        opener = urllib.request.build_opener(auth_handler)
                        urllib.request.install_opener(opener)
                        if start_pos:
                            request.add_header("range", "bytes=%d-" % start_pos);
                        timeout_mainmedia = 5
                        if from_mediapro:
                            timeout_mainmedia = HTTPTIMEOUT_GET_MEDIAPRO
                        handle = urllib.request.urlopen(url=request, timeout=timeout_mainmedia)
                    break
                except Exception as e:
                    ep(e)
                    lp("access SxS error count:" + str(err_cnt))
                    # リトライエラーの場合
                    if not retry or err_cnt == err_max - 1:
                        # 例外をコール元に上げる
                        raise e
                    else:
                        # 100ms後にリトライする
                        time.sleep(0.1)

    elif scheme == "ftp" and path:
        if is_trim:
            handle = get_handle_partial_pdw(url, start_pos)
        else:
            handle = get_handle_pdw(url, start_pos)

    if not handle:
        ep("get_handle() failed: " + url_encoded)

    return handle

## 再開可能URL判定処理.
#  @param url 転送元ファイルURL.
#  @return True:再開可 / False:再開不可.
def is_resumable_url(url):
    if isinstance(url, str):
        scheme, host, media, path, qparams = get_url_info(url)
        return scheme == "file" or scheme.startswith("http")
    return False

# ----

children = {}

## シグナル受領処理.
#  @param sig シグナル.
#  @param frame フレーム.
#  @return なし.
def catch_sig(sig, frame):
    global children
    child_pid = children[os.getpid()]

    print("Interrupted by the signal " + str(sig), file=sys.stderr)
    print("Killing %d" % child_pid, file=sys.stderr)

    try:
        os.kill(child_pid, signal.SIGKILL)
    except Exception as e:
        # no such process?
        pass

    sys.exit(1)

## シグナルハンドラ設定処理.
#  @return なし.
def set_sig_handlers():
    signal.signal(signal.SIGINT,  catch_sig)
    signal.signal(signal.SIGTERM, catch_sig)
    signal.signal(signal.SIGHUP,  catch_sig)
    signal.signal(signal.SIGQUIT, catch_sig)

## クライアント起動処理.
#  @param client クライアント.
#  @return なし.
def start_client(client):
    mach = platform.machine()

    if mach == "armv7l":
        client.start()
    else:
        global children
        child_pid = os.fork()
        if child_pid == -1:
            # error.
            raise Exception("Failed to fork")
        elif child_pid == 0:
            client.start()
        else:
            # parent process.
            assert child_pid > 0
            children[os.getpid()] = child_pid
            set_sig_handlers()
            # wait for child process to exit.
            os.wait()

## ストリーミングの状態更新(CCM-TX間プロトコル仕様チェック).
#  @param state ストリーミング状態の更新値.
#  @return なし.
def update_streaming_state_safety(state):
    # ストリーミングの状態(内部参照用)を更新
    pmsg = { "wa.Streaming_Status_internal" : state }

    # "Preparation"以外の状態に更新する場合(SCJ-40288対応)
    # ※本来は、CCM-TX間プロトコル仕様で定義の"NotReady"/"Off"/"Streaming"/"Error"のみを許容すべき
    if state != "Preparation":
        # ストリーミングの状態(外部参照用)を更新
        pmsg.update({ "Network.Service.Streaming.Status#livestreaming" : state })
    return pmsg

## 対象のModel IDかチェック.
#  @param target 対象Model IDリスト.
#  @return True:対象 / False:対象外.
def is_model_id(targets):
    ret = False
    with closing(db_factory()) as db:
        sql = "select key, value from properties where key = 'wa.ModelId'"
        _, model_id = db.execute(sql).fetchone()
        if model_id in targets:
            ret = True
    return ret
