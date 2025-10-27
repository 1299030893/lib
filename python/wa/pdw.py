# -*- coding: utf-8 -*-

import ftplib
import threading
import datetime
import os
import time
import traceback

from log import lp, ep
from url import get_credential_cam, get_hostname_cam, get_url_info

# classes for FTPd on PDW camcoders

# keep alive time(msec) after release_handle() called and it refcount is zero
POOL_TIMEOUT_MS = 3000
# minimum login interval(msec)
LOGIN_INTERVAL_MS = 2000

class connpool_ftp(object):
    ''' PDWカムコーダ上のFTPサーバへログインしたftplib.FTPインスタンスを一定時間保持するためのクラス '''
    def __init__(self, hostname, username, password):
        self.ftp = None
        self.cond = threading.Condition()
        self.hostname = hostname
        self.username = username
        self.password = password
        self.refcount = 0
        self.timeout = datetime.datetime.now()
        self.timeout_guard_login = datetime.datetime.now()
        self.th = None
        self.disc_info = None
        
        super(connpool_ftp, self).__init__()
        
    def __get_disc_info(self, ftp):
        import xml.etree.cElementTree as et
        from io import StringIO as sio
        
        assoc = {}
        try:
            s = ftp.transfercmd("retr MEDIAPRO.XML")
            data = s.makefile().read()
            s.close()
            ftp.voidresp()
            
            if isinstance(data, str):
                data = data

            ftp.set_debuglevel(0)
            for event, elem in et.iterparse(sio(data)):
                tag_name = elem.tag.lower()[elem.tag.find("}")+1:]
                if tag_name in ("material", "relevantinfo"):
                    if "uri" in elem.attrib:
                        key = elem.attrib["uri"]
                        if isinstance(key, str):
                            key = key
                        assoc[key] = elem.attrib
                        assoc[key]["filesize"] = ftp.size(key)
        except Exception as e:
            ftp.abort()
            lp(str(e))
            traceback.print_exc()
            raise e
        finally:
           ftp.set_debuglevel(2)
        
        return assoc

    def get_size(self, url):
        ''' サイズ情報を取得する　URLがTrim転送のものであれば、概算値を返す'''
        if self.disc_info == None:
            ftp = self.get_handle()
            self.release_handle(ftp)
        
        _, _, _, path, qparam = get_url_info(url)
        if isinstance(path, str):
            path = path
        if not path.startswith("/"):
            path = os.path.abspath("/" + path) # ./Clip/hoge.MXF -> /Clip/hoge.MXF
        
        if path in list(self.disc_info.keys()):
            if "inFrame" in qparam and "outFrame" in qparam \
                and path.lower().endswith(".mxf"): # XXX only supports MXF files

                size = self.disc_info[path]["filesize"]
                dur = int(self.disc_info[path]["dur"])
                inf = int(qparam["inFrame"])
                outf = int(qparam["outFrame"])
                
                return int(size * (float(outf-inf)/dur))
            else:
                return self.disc_info[path]["filesize"]
        else:
            lp("no path found in disc" + path)
        
        return 0

    def release_handle(self, handle):
        ''' get_handle() で取得したハンドルを解放する '''
        self.cond.acquire()
        if handle != self.ftp:
            ep("invalid handle specified")
        else:
            if self.refcount > 0:
                self.refcount = self.refcount - 1
            if self.refcount == 0:
                self.timeout = datetime.datetime.now() \
                    + datetime.timedelta(milliseconds=POOL_TIMEOUT_MS)
                self.cond.notify()
            lp("refcount = " + str(self.refcount))
        self.cond.release()
    
    def get_handle(self):
        ''' ftplib.FTPのインスタンスを取得する  '''
        if self.th == None:
            self.th = threading.Thread(target=self.thread_entry)
            self.th.start()
        
        self.cond.acquire()
        exc = None
        
        # wait certain time for ftp server to down the login user count
        delta = (self.timeout_guard_login - datetime.datetime.now()).total_seconds()
        if delta > 0:
            lp("sleep for " + str(delta) + " seconds to next login")
            time.sleep(delta)
            
        try:
            if self.ftp == None:
                self.ftp = ftplib.FTP(self.hostname, self.username, self.password, timeout=5)
                self.ftp.set_pasv(False)
                self.ftp.set_debuglevel(2)
                self.disc_info = self.__get_disc_info(self.ftp)
            self.refcount = self.refcount + 1
            lp("refcount = " + str(self.refcount))
        except Exception as e:
            ep(e);
            exc = e
            traceback.print_exc()
        self.cond.release()
        if exc != None:
            self.release_handle(self.ftp)
            raise exc
        return self.ftp
    
    def thread_entry(self):
        ''' 参照カウントが0になった時に、一定時間待って接続を解除するための待ちを行うスレッド '''
        self.cond.acquire()
        while True:
            if self.refcount > 0:
                lp("refcount is not zero")
                self.cond.wait()
            else:
                delta = (datetime.datetime.now() - self.timeout).total_seconds()
                if delta > 0: # if timeout exceeded
                    if self.ftp != None:
                        lp("temp ftp connection closing...")
                        self.ftp.close()
                        self.timeout_guard_login = datetime.datetime.now() \
                            + datetime.timedelta(milliseconds=LOGIN_INTERVAL_MS)
                        self.ftp = None
                        self.disc_info = None
                        self.cond.notify()
                    self.cond.wait()
                else:
                    lp("wait for " + str(-delta) + " seconds to close temp ftp connection")
                    self.cond.wait(-delta)
        self.cond.release()
    
    def wait_disconnect(self):
        ''' FTPへログイン中であれば、接続が切れるまで待つ '''
        self.cond.acquire()
        while self.ftp != None:
            self.cond.wait()
        self.cond.release()

# ----

def get_handle_pdw(url, start_pos):
    handle = file_pdw(url)
    return handle

def get_handle_partial_pdw(url, start_pos):
    handle = file_partial_pdw(url)
    return handle

# ----

class file_pdw_base(object):
    ''' PDWカムコーダからFTP経由でファイルを取得するファイルライクオブジェクトのベースクラス '''
    CHUNKSIZE = 256 * 1024 # default read size for recv()
    
    def __init__(self, url):
        global connpool_ftp_instance
        
        self.closed = False
        _, _, _, self.path, self.qparam = get_url_info(url)
        if isinstance(self.path, str):
            self.path = self.path
        self.ftp = connpool_ftp_instance.get_handle()
        self.data_handle = None
        self.__size = 0 # get_size() moved to connpool_ftp class
        
        super(file_pdw_base, self).__init__()

    def __del__(self):
        if self.closed == False:
            self.close()
            
    def get_data_handle(self):
        ''' この関数を継承先のクラスで実装する 
            ソケットオブジェクトとして振る舞うオブジェクトを返すこと '''
        raise NotImplementedError("get_data_handle() must be overridden")
    
    def read(self, size = -1):
        error = 0
        while not self.data_handle and error < 5:
            import time
            try:
                self.data_handle = self.get_data_handle()
            except Exception as e:
                lp(str(e))
                traceback.print_exc()
                error += 1
                time.sleep(1)
            
        if size == -1:
            size = file_partial_pdw.CHUNKSIZE
        return self.data_handle.recv(size)
    
    def close(self):
        if self.closed == False:
            if hasattr(self, "data_handle") and self.data_handle != None:
                lp("handle closing...")
                self.data_handle.close()
                delattr(self, "data_handle")
                if hasattr(self, "ftp"):
                    try:
                        self.ftp.voidresp()
                    except ftplib.error_temp as e:
                        lp("error response on close(). aborted? " + str(e))
                
            if hasattr(self, "ftp"):
                global connpool_ftp_instance
                connpool_ftp_instance.release_handle(self.ftp)
                
            self.closed = True
    
    def seek(self, offset, whence = os.SEEK_SET):
        # do not support resume atm
        pass

    def size(self):
        return self.__size


class file_pdw(file_pdw_base):
    ''' PDWカムコーダからFTP経由でファイル全体のデータを取得するファイルライクオブジェクト '''
        
    def get_data_handle(self):
        self.ftp.voidcmd("TYPE I")
        return self.ftp.transfercmd("RETR " + self.path)


class file_partial_pdw(file_pdw_base):
    ''' PDWカムコーダからFTP経由でファイルの一部のデータを取得するファイルライクオブジェクト '''
    
    def __get_trans_cmd(self):
        if int(self.qparam["inFrame"]) > int(self.qparam["outFrame"]):
            raise ValueError("inFrame is greater than outFrame")
        
        transfer_size = str(int(self.qparam["outFrame"]) - int(self.qparam["inFrame"]) + 1)
        args = ["site", "repfl", '"' + self.path + '"', 
                self.qparam["inFrame"], transfer_size]
        lp(" ".join(args))
        return " ".join(args)
    
    # ----
    
    def get_data_handle(self):
        return self.ftp.transfercmd(self.__get_trans_cmd())
        
# ----
 
# singleton instance of connpoll
__username, __password = get_credential_cam()
__hostname = get_hostname_cam()
connpool_ftp_instance = connpool_ftp(__hostname, __username, __password)


