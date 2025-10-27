#!/usr/bin/env python
# -*- coding: utf-8 -*-

# comment style from http://works.surgo.jp/translation/pyguide.html

import os
import socket
import json
import threading
import time
import re
import subprocess

from util import ep, lp, db_tls_instance
import dbkeydef

class client(threading.Thread):
    """ Common python client class of Wireless Adapter
    
    dispatcher からのメッセージを受ける/送る側とでそれぞれ別のコンテキストを
    使用するため、 threading.Thread を継承している
    
    内部で生成されるスレッドのコンテキストが dispatcher から
    メッセージを受け、内部のリストにメッセージの内容を保存する
    その後、条件変数を介してメッセージを送る側のコンテキスト(start() を呼んだコンテキスト)
    に受信を通知し、そのコンテキストで受信したメソッドそれぞれの
    処理が行われる
        
    Attributes:
            prefix: クライアントのニックネーム
            cond: スレッド間でのメッセージのやり取りに使う条件変数
            terminated: クライアントが terminate メッセージを受け取ったかどうか
            msgid: メッセージ送信の識別に使用する id の現在値
            db: sqlite3 のインスタンス
    
    """
    
    def __init__(self, prefix):
        """ コンストラクタ """
        threading.Thread.__init__(self)
        sockfile = "/tmp/" + prefix + "_socket"
        if os.path.exists(sockfile):
            os.remove(sockfile)
        self.__conn = None
        self.__s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.__s.bind(sockfile)
        self.__s.listen(10)
        self.prefix = prefix
        self.__msgs = []
        self.__syncmsgs = []
        self.cond = threading.Condition()
        self.send_cond = threading.Condition()
        self.terminated = False
        self.msgid = 0
        self.db = self.get_db()
        self.name = prefix + "_client"
        
    def get_db(self):
        """ スレッドごとのsqlite3インスタンスを返す """
        return db_tls_instance.get_db()
    
    def get_locked_cur(self):
        return db_tls_instance.get_locked_cur()

    def start(self):
        """ client の処理を開始する """
        threading.Thread.start(self)
        self.__proc_msg()
        self.join()
        
        self.__s.close()
        sockfile = "/tmp/" + self.prefix + "_socket"
        os.remove(sockfile)

    def run(self):
        """ メッセージ受信処理　start() 
            を呼んだコンテキストとは別のコンテキスト
        """
        lp("c:Waiting for dispatcher...")
        self.__conn, addr = self.__s.accept()
        fp = self.__conn.makefile()
        lp("c:Accepted")
        self.on_accept()
        while True:
            msg = None
            try:
#                msgs = self.__conn.recv(10240)
                msg = fp.readline()
            except Exception as e:
                lp(e)

            if msg == "" or not msg:
                lp("c:Disconnected")
                break
            
            msg = json.loads(msg.strip())
            lp("c:Message received for " + str(msg["method"]))
            
            for syncmsg in self.__syncmsgs:
                if syncmsg.get("msgid") == msg.get("msgid")\
                      and syncmsg.get("method","") + ".result" == msg.get("method",""):
                    cond = syncmsg.get("cond")
                    syncmsg["result"] = msg
                    cond.acquire()
                    cond.notify()
                    cond.release()
                    break

            self.cond.acquire()
            self.__msgs.append(msg)
            self.cond.notify()
            self.cond.release()
            if msg["method"] == self.prefix + ".terminate":
                lp("c:terminate received. thread function will exit.")
                break

    def __method2funcname(self, method):
        """ メソッド名から呼び出すべき関数名に変換する """

        # xxx: 先頭以外に self.prefix./COMN. を含んでいるとダメ
        if method.startswith("COMN"):
            funcname = method.replace("COMN.", "")
        elif method.startswith(self.prefix):
            funcname = method.replace(self.prefix + ".", "")
        else:
            funcname = method.lower()
        return funcname.replace(".", "_")
    
    def __proc_msg(self):
        """ 受信したメッセージから対応する関数を呼びだす """
        self.cond.acquire()
        while True:
            while len(self.__msgs) == 0 \
                and not self.terminated:
                self.cond.wait()
            if self.terminated and len(self.__msgs) == 0:
                lp("c:set_terminate called")
                break
            
            msg = self.__msgs.pop(0)
            self.cond.release()

            funcname = self.__method2funcname(msg["method"])

            try:
                funcimpl = getattr(self, funcname)
            except Exception as e:
#                ep("c:Function did not exist for " + msg["method"] + " -> " + funcname)
                funcimpl = getattr(self, "default_method_handler")

            response = funcimpl(msg)

#            lp("c:Message processed")
#            lp("c:Request: " + json.dumps(msg))
            
            if response:
#                lp("c:Response: " + json.dumps(response))
                self.send(response)
            else:
                #lp("c:No response")
                pass

            
            self.cond.acquire()
        self.cond.release()

    def execmd(self, cmd):
        """ shellにcommandを実行させる。
        Args:
            cmd: 実行したいshell command
        
        Returns:
            無し
            
        """
        lp("c:" + cmd)
        subprocess.call(cmd, shell=True)

    def popen(self, cmd):
        """ shellにcommandを実行させる。標準出力を戻値として返す。
        Args:
            cmd: 実行したいshell command
        
        Returns:
            stdouterr
            
        """
        # lp("c:popen cmd = " + cmd)
        cwd = "." # work directry is here.
        p = subprocess.Popen(cmd, shell=True, cwd=cwd,
                     stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,
                     close_fds=True)
        # get object.
        (stdouterr, stdin) = (p.stdout, p.stdin)
        # return return code by str(p.wait())
        return stdouterr, str(p.wait())

    def get_last_line(self, stdouterr):
        last_line = ""
        while True:
            line = stdouterr.readline()  # get line include carriage return.
            if not line:
                break
            last_line = line # keep last line.
        # strip carriage return.
        last_line = last_line.rstrip()
        if isinstance(last_line, bytes):
            return last_line.decode()
        else:
            return last_line

    def on_accept(self):
        """ dispatcher との通信が確立した際に呼ばれるイベントハンドラ """
        pass

    def set_terminate(self):
        """ スレッドを終了し、 start() を抜ける
        
            dispatcher から terminate が呼ばれた際に呼び出す必要がある
        """
        self.terminated = True
        self.cond.acquire()
        self.cond.notify()
        self.cond.release()
        
    def send(self, hash, sync = False):
        """ メッセージを送信する
        
        Args:
            hash: dict メッセージ内容
            sync: bool メッセージに対する応答があるまでブロックするか
        
        Returns:
            sync が False の場合 None
            sync が True の場合、送ったメッセージに対する応答の dict
        
        """
        # クラスのsend_condのロックを取得する.
        self.send_cond.acquire()
        ret = None
        cond = None
        import time
        while self.__conn == None:
            lp("self.__conn = " + str(self.__conn))
            time.sleep(0.3)
        # msgidを取得する.
        msgid = hash.get("msgid")
        # method名を取得
        method = hash.get("method","")

        # 応答待ちフラグにFalseを設定する.
        do_wait = False

        # メッセージに対する応答があるまでブロックする場合.
        if sync:
            # msgidが文字列で数字のみの場合.
            if isinstance(msgid, str) and msgid.isdigit():
                # 条件変数condを生成する.
                cond = threading.Condition()

                # クラスのcondのロックを取得する.
                self.cond.acquire()

                # クラスの辞書__syncmsgsにmsgid、cond、resultを追加する.
                self.__syncmsgs.append({
                    "msgid": msgid,
                    "method":method,
                    "cond": cond,
                    "result": None
                })

                # クラスのcondのロックを開放する.
                self.cond.release()

                # condのロックを開放する.
                cond.acquire()

                # 応答待ちフラグにTrueを設定する.
                do_wait = True
            else:
                ep("c:invalid msgid for sync send");

        data = json.dumps(hash) + "\n"



        # ソケットに送信する.
        if isinstance(data,str):
            self.__conn.sendall(data.encode())
        elif isinstance(data,bytes):
            self.__conn.sendall(data)

        # クラスのsend_condのロックを開放する.
        self.send_cond.release()

        # 応答待ちフラグにTrueの場合.
        if do_wait:
            # hashを初期化する.
            hash = None

            # condがnotifyされるまで待機する.
            cond.wait()

            # ソケットで受信したメッセージを順次読み出す.
            for elem in self.__syncmsgs:
                # 受信メッセージのcondが送信時に設定したcondと一致した場合.
                if elem["cond"] == cond:
                    # 当該メッセージをhashに取り込む.
                    hash = elem
                    # ※一致したのだからここでbreakでは？

            # 受信メッセージからresultを取得する.
            ret = hash.get("result")

            # condのロックを開放する.
            cond.release()
            
            # クラスのcondのロックを取得する.
            self.cond.acquire()

            # クラスの辞書__syncmsgsから当該メッセージを削除する.
            self.__syncmsgs.remove(hash)

            # クラスのcondのロックを開放する.
            self.cond.release()
        
        return ret

    def make_response(self, msg, iserror=False, result_str="TODO: IMPL Error Message"):
        """ 応答メッセージを生成する
        
        Args:
            msg: dict 応答を返したいメッセージ
            iserror: bool 生成したいメッセージはエラー応答かどうか
            result_str: string エラー応答を返答する際のエラーメッセージ
        
        Returns:
            応答メッセージの dict
        
        """
        
        to = "NULL"
        if "replyto" in msg:
            to = msg.get("replyto")
        if to == "NULL" and "from" in msg:
            to = msg.get("from")
        
        if iserror:
            return {
                "msgid": msg.get("msgid"),
                "method": msg.get("method") + ".result",
                "param": "NULL",
                "error": {
                    "process_name": self.prefix,
                    "reason": result_str
                },
                "result": {
                    "result": "failure"
                },
                "from": self.prefix,
                "to": to
            }
        else:
            return {
                "msgid": msg.get("msgid"),
                "method": msg.get("method") + ".result",
                "param": "NULL",
                "error": "NULL",
                "result": {
                    "result": "success"
                },
                "from": self.prefix,
                "to": to
            }

    def get_msgid(self):
        """ 次に使用すべき msgid を返す """
        self.msgid = self.msgid + 1
        return str(self.msgid)

    def _get_properties(self, props):
        """ 内部DBからデータを取得する
        
        props に存在しないキーを指定した際の返答は不正となるので注意
        
        Args:
            props: list 取得したいデータのキー
        
        Returns:
            取得したいキー文字列を key、取得したデータを value とする dict
        
        """
        if isinstance(props, list):
            sql = "select key, value from properties \
                    where key in (" + ",".join(["?"] * len(props)) + ");"
            try:
                db = self.get_db()
                cur = db.execute(sql, props)
                ret = {}

                for record in cur.fetchall():
                    key = record[0]
                    value = record[1]
                    ret[key] = value

                return ret
                    
            except Exception as e:
                ep(e)
        else:
            ep("arg is not list but " + type(props))
        
        return {}

    def validate_properties(self, targets):
        """ 内部DBデータを設定する前に、値が正しそうか検証する
        
        Args:
            targets: dict 更新したい内部DBのキー文字列を key に、key に設定したい値を value とした dict
        Returns:
            検証が成功した場合 True
            検証に失敗した場合 False
        
        """
        ok, ng = self.validate_properties_core(targets)
        return len(ng) == 0
        
    prog_ipv4addr = re.compile("^(([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\\.){3}([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])$")
    prog_ipv4addr_fqdn = re.compile("(?=^.{4,255}$)(^((?!-)[a-zA-Z0-9-]{0,62}[a-zA-Z0-9]\\.)+[a-zA-Z]{2,63}$)|^(([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\\.){3}([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])$")
    prog_ipv4addr_fqdn_hostname = re.compile(
        "(?=^.{4,255}$)(^((?!-)[a-zA-Z0-9-]{0,62}[a-zA-Z0-9]\\.)+[a-zA-Z]{2,63}$)" +
        "|^(([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])\\.){3}([1-9]?[0-9]|1[0-9]{2}|2[0-4][0-9]|25[0-5])$" +
        "|^[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,126}[a-zA-Z0-9])?$"
    )
    prog_stream_userpass = re.compile("^[a-zA-Z0-9!%*+,-.=_]{1,128}$")
    # ex) 2013-07-08T18:53:28+0900
    prog_datetime = re.compile("^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\+|\-)(\d{4})$")
    # Length is 1-128byte, and it allows only [a-zA-Z0-9\-] without - at top or end of hostname.
    prog_hostname = re.compile("^[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,126}[a-zA-Z0-9])?$")
    prog_mp4pass = re.compile("^[\x21-\x7e]{8,32}$")
    prog_destination_addr = re.compile("(?=^.{0,255}$)(^[a-zA-Z0-9-.]+$)")
    prog_headtail_alphanumeric = re.compile("^[a-zA-Z0-9].*[a-zA-Z0-9]$")
    prog_empty = re.compile("^$")

    def validate_properties_core(self, targets):
        """ 内部DBデータを設定する前に、値が正しそうか検証する
        
        Args:
            targets: dict 更新したい内部DBのキー文字列を key に、key に設定したい値を value とした dict
        Returns:
            検証に成功したkeyのlistを初めの要素、 検証に失敗したkeyのlistを2番目の要素とした tuple
            DB定義において、入力規則が設定されていないkeyについては、常に検証が成功したとみなす
        
        """
        a = dbkeydef.assoc
        ok = []
        ng = []

        for k,v in list(targets.items()):
            is_valid = True
            if k in a and "valtype" in a[k]:
                valtype = a[k]["valtype"]

                if "valopt" in a[k]:
                    valopt = a[k]["valopt"]

                if valtype == "list":
                    if v not in list(map(str, valopt)):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "range":
                    (s, e) = valopt
                    try:
                        if not (s <= float(v) <= e):
                            ep("Value error " + k)
                            is_valid = False
                    except Exception as e:
                        ep("invalid value error " + v)
                        is_valid = False
                elif valtype == "length":                   
                    (lower, upper) = valopt
                    if not (lower <= len(v) <= upper):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "ipv4addr_hostname":
                    if not client.prog_ipv4addr_fqdn.match(v):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "ipv4addr_fqdn_hostname":
                    if not (client.prog_ipv4addr_fqdn.match(v) or client.prog_hostname.match(v)):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "ipv4addr":
                    if not v == "": # Empty value is ok.
                        if not client.prog_ipv4addr.match(v):
                            ep("Value error " + k)
                            is_valid = False
                elif valtype == "ipv4addr_subnetmask":
                    if not v == "": # Empty value is ok.
                        # "0.0.0.0" is error.
                        if v == "0.0.0.0" or not client.prog_ipv4addr.match(v):
                            ep("Value error " + k)
                            is_valid = False
                elif valtype == "ipv4addr_ntp_server":
                    if not v == "": # Empty value is ok.
                        if not client.prog_hostname.match(v): # hostname is ok. (abc)
                            (s, e) = valopt
                            if not (s <= len(v) <= e) or not client.prog_ipv4addr_fqdn.match(v):
                                ep("Value error " + k)
                                is_valid = False
                elif valtype == "stream_userpass":
                    if not client.prog_stream_userpass.match(v):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "datetime":
                    if not client.prog_datetime.match(v):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "hostname":
                    if not client.prog_hostname.match(v):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "mp4_pass":
                    if v != "" :
                      if not client.prog_mp4pass.match(v):
                        ep("Value error " + k)
                        is_valid = False
                elif valtype == "destination_addr":
                    if not client.prog_destination_addr.match(v) and not client.prog_empty.match(v):
                        ep("Value error " + k)
                        is_valid = False
            
            if is_valid:
                ok.append(k)
            else:
                ng.append(k)
                
        return ok, ng
    
    def _get_capabilities(self, caps):
        """ 内部DBからデータを取得する
        
        caps に存在しないキーを指定した際の返答は不正となるので注意
        
        Args:
            caps: list 取得したいデータのキー
        
        Returns:
            取得したいキー文字列を key、取得したデータを value とする dict
            ただし、valueは str を要素に持つ array になる
        
        """
        if isinstance(caps, list):
            sql = "select key, value from capabilities \
                    where key in (" + ",".join(["?"] * len(caps)) + ");"
            try:
                db = self.get_db()
                cur = db.execute(sql, caps)
                ret = {}

                for record in cur.fetchall():
                    key = record[0]
                    value = record[1]
                    if key in ret:
                        ret[key].append(value)
                    else:
                        ret[key] = [value]

                return ret
                    
            except Exception as e:
                ep(e)
        else:
            ep("arg is not list but " + type(caps))
        
        return {}

   
    def _set_properties(self, hash, is_update=True):
        """ 内部DBにデータを設定する
        
        複数のキーの情報更新を要求したが、いずれかのキーの更新に
        失敗した場合は、DBをロールバックし、DBの内容は変更しない
        
        Args:
            hash: dict 更新したい内部DBのキー文字列を key に、key に設定したい値を value とした dict
            is_update: bool 更新したDBをbackupしたい場合はTrue.不要ならFalse.
        Returns:
            処理が成功した場合 True
            内部にキーが存在しない場合や、SQL の実行に失敗した場合 False
        
        """
        if isinstance(hash, dict):
            logs = []
            
            with self.get_locked_cur() as cur:
                if is_update:
                    hash["wa.IsUpdateDatabase"] = "1"

                sql = "update properties set value = ? where key = ?;"
                for key in list(hash.keys()):
                    if cur.execute(sql, (hash[key], key)) == None:
                        raise Exception("sql exec failed " + str(sql))
                    logs.append("update key " + key + " <- '" + hash[key] + "'")
                
            lp(", ".join(logs))
            return True
        else:
            ep("arg is not dict but " + str(type(hash)))
            return False

    def _set_properties_log_filter(self, hash, is_update=True):
        """ 内部DBにデータを設定する(資産情報を含むデータ版)
        
        複数のキーの情報更新を要求したが、いずれかのキーの更新に
        失敗した場合は、DBをロールバックし、DBの内容は変更しない
        
        キーが資産情報だった場合、ログ内容のvalueを伏字にする
        
        Args:
            hash: dict 更新したい内部DBのキー文字列を key に、key に設定したい値を value とした dict
            is_update: bool 更新したDBをbackupしたい場合はTrue.不要ならFalse.
        Returns:
            処理が成功した場合 True
            内部にキーが存在しない場合や、SQL の実行に失敗した場合 False
        
        """
        key_filters = {"Security.Credential#wa.key",
                       "Security.Credential#wa.value",
                       "Security.Credential#cam.key",
                       "Security.Credential#cam.value",
                       "Security.Credential#gossid.value",
                       "Security.Credential#prefssid.value",
                       "Security.Credential#ccm.key",
                       "Security.Credential#ccm.value",
                       "Security.Credential#ftp_preset1.key",
                       "Security.Credential#ftp_preset1.value",
                       "Security.Credential#ftp_preset2.key",
                       "Security.Credential#ftp_preset2.value",
                       "Security.Credential#ftp_preset3.key",
                       "Security.Credential#ftp_preset3.value",
                       "wa.default_server_setting_ccm0",
                       "System.Network.Privatekey#credential"
                      }

        if isinstance(hash, dict):
            logs = []
            
            with self.get_locked_cur() as cur:
                if is_update:
                    hash["wa.IsUpdateDatabase"] = "1"

                sql = "update properties set value = ? where key = ?;"
                for key in list(hash.keys()):
                    if cur.execute(sql, (hash[key], key)) == None:
                        raise Exception("sql exec failed " + str(sql))
                    if key in key_filters:
                        logs.append("update key " + key + " <- '" + "*****" + "'")
                    else:
                        logs.append("update key " + key + " <- '" + hash[key] + "'")

            lp(", ".join(logs))
            return True
        else:
            ep("arg is not dict but " + str(type(hash)))
            return False

    def _set_capabilities(self, hash, is_update=True):
        """ 内部DBにデータを設定する
        
        複数のキーの情報更新を要求したが、いずれかのキーの更新に
        失敗した場合は、DBをロールバックし、DBの内容は変更しない
        
        Args:
            hash: dict 更新したい内部DBのキー文字列を key に、value に設定したい値を str もしくは list で設定
                  value が str の場合、table 内 key の value すべてがその値で置き換わる
                  value が list の場合、tables 内 key の value が、array に記述された順番に置き換わる
                  ex)
                  　以下のようなDB内レコードがあった場合
                  　　key = hoge, value = 1
                  　　key = hoge, value = 2
                  　　key = hoge, value = 3
                  　_set_capabilities({"hoge": "STR"})　実行後のDB内レコードは
                  　　key = hoge, value = STR
                  　　key = hoge, value = STR
                  　　key = hoge, value = STR
                  　となる
                  　_set_capabilities({"hoge": ["A", "B", "C"]})　実行後のDB内レコードは
                  　　key = hoge, value = A
                  　　key = hoge, value = B
                  　　key = hoge, value = C
                  　となる
            is_update: bool 更新したDBをbackupしたい場合はTrue.不要ならFalse.
        Returns:
            処理が成功した場合 True
            内部にキーが存在しない場合や、SQL の実行に失敗した場合 False
        
        """
        if isinstance(hash, dict):
            logs = []
            
            with self.get_locked_cur() as cur:
                sql_key = "update capabilities set value = ? where key = ?;"
                sql_id = "update capabilities set value = ? where id = ?;"
                sql_get_id = "select id from capabilities where key = ?;"

                for key in list(hash.keys()):
                    value = hash[key]
                    is_str = isinstance(value, str)
                    is_list = isinstance(value, list)
                    if is_str:
                        if cur.execute(sql_key, (value, key)) == None:
                            raise Exception("sql exec failed " + str(sql_key))
                    elif is_list and len(value) == 1:
                        if cur.execute(sql_key, (value[0], key)) == None:
                            raise Exception("sql exec failed " + str(sql_key))
                    elif is_list:
                        result = cur.execute(sql_get_id, (key,)).fetchall()
                        ids = [t[0] for t in result]
                        nid = len(ids)
                        if len(ids) != len(value):
                            lp("length mismatch DB:" + str(nid) + " vs Req:" + str(len(value)))
                        for i in range(0, nid):
                            if cur.execute(sql_id, (str(value[i]), ids[i])) == None:
                                raise Exception("sql exec failed " + str(sql_id)
                                        + " " + str((str(value[i]), ids[i])))
                    else:
                        raise Exception("invalid value type " + str(type(value)))

                    logs.append("update key " + key + " <- '" + str(value) + "'")

                if is_update:
                    sql = "update properties set value = ? where key = ?;"
                    if cur.execute(sql, ("wa.IsUpdateDatabase", "1")) == None:
                        raise Exception("sql exec failed " + str(sql))
               
            lp(", ".join(logs))
            return True
        else:
            ep("arg is not dict but " + str(type(hash)))
            return False

    def _send_notify_property_value_changed(self, keys):
        """ 変更した内部DBキーを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            keys: list 変更した内部DBのキー名 '#'が付いていてもOK
        
        """

        propname_suffix_split_re = re.compile("#|$")
        suffix_map_split_re = re.compile("\\.|$")
        suffix_arr_split_re = re.compile("-|$")

        uniq_keys = list(set([propname_suffix_split_re.split(key)[0] for key in keys]))
        expr = " or ".join(["key like ?"] * len(uniq_keys))
        sql = "select key, value from properties where " + expr + ";"

        db = self.get_db()
        data = db.execute(sql, [key + "%" for key in uniq_keys]).fetchall()

        # WA3.5の暗号化対応で一部のユーザ名/パスワードはDB上で空設定されているため、
        # Security.Credentiaの更新通知がある場合、PWECプロセスから暗号化対象の値を取得し通知する
        if any(key.startswith("Security.Credentia") for key in keys):
            target_keys = [
                "Security.Credential#wa.key",
                "Security.Credential#wa.value",
                "Security.Credential#cam.key",
                "Security.Credential#cam.value",
                "Security.Credential#prefssid.value",
                "Security.Credential#ccm.key",
                "Security.Credential#ccm.value",
            ]
            get_key_msg = {
                "msgid": self.get_msgid(),
                "method": "PWEC.get_properties",
                "param": target_keys,
                "error": "NULL",
                "result": "NULL",
                "from": self.prefix,
                "to": "PWEC"
            }
            get_key_ret = self.send(get_key_msg,sync=True)
            ret_prop = get_key_ret["result"]["data"]
            data.extend(ret_prop.items())

        param = {}
        for record in data:
            key, value = record

            keydef = dbkeydef.assoc.get(key)
            if not isinstance(keydef, dict):
                ep("key " + key + " is not in dbkeydef")
                continue
            keytype = keydef.get("type")

            try:
                list_tmp = propname_suffix_split_re.split(key)
                propname = list_tmp[0]
                suffix   = list_tmp[1]
            except Exception:
                propname = key
                suffix = ""

            if keytype == "string":
                param[propname] = value
            elif keytype in ["int", "int64"]:
                try:
                    value = int(value)
                except Exception:
                    ep("cannot convert value " + value + " to int")
                    value = 0
                param[propname] = value
            elif keytype == "bool":
                try:
                    value = bool(int(value))
                except Exception:
                    ep("cannot convert value " + value + " to int")
                    value = False
                param[propname] = value
            elif keytype in ["array", "arrayint", "arrayint64"]:
                if not param.get(propname): param[propname] = []

                if keytype in ["arrayint", "arrayint64"]:
                    try:
                        value = int(value)
                    except Exception:
                        ep("cannot convert value " + value + " to int")
                        value = 0
                
                param[propname].append(value)
            elif keytype in ["maparr", "maparrint"]:
                suffix_split_arr = suffix_arr_split_re.split(suffix)
                id = suffix_split_arr[0]

                if not param.get(propname): param[propname] = {}
                if not param[propname].get(id): param[propname][id] = []
            
                if keytype == "maparrint":
                    try:
                        value = int(value)
                    except Exception:
                        ep("cannot convert value " + value + " to int")
                        value = 0
                    
                param[propname][id].append(value)
            elif keytype in ["mapk", "mapv"]:
                suffix_split_map = suffix_map_split_re.split(suffix)
                id = suffix_split_map[0]
                kv = suffix_split_map[1]

                if not param.get(propname): param[propname] = {}
                if not param[propname].get(id): param[propname][id] = {}
                if kv == "key": # mapk
                    if len(param[propname][id]) == 0:
                        param[propname][id] = {value: "temp"}
                    else:
                        kvvalue = list(param[propname][id].items())[0][1]
                        param[propname][id] = {value:kvvalue}
                        # REQDIAD2-6006:資産情報出力抑制のためにコメントアウト
                        # ep(param[propname][id])
                elif kv == "value": # mapv
                    if len(param[propname][id]) == 0:
                        param[propname][id] = {"temp": value}
                    else:
                        kvkey = list(param[propname][id].items())[0][0]
                        param[propname][id][kvkey] = value

            elif keytype in ["mapint", "mapint64", "mapfloat", "mapbool", "map"]:
                
                if keytype in ["mapint", "mapint64"]:
                    try:
                        value = int(float(value))
                    except Exception:
                        value = 0
                elif keytype == "mapfloat":
                    try:
                        value = float(value)
                    except Exception:
                        value = 0.0
                elif keytype == "mapbool":
                    if value == "0" or value.lower() == "false":
                        value = False
                    else:
                        value = True
            
                if not param.get(propname): param[propname] = {}
                
                # exception case: System.Error and System.Warning with empty string wont be added
                if not (propname in ["System.Error", "System.Warning"] and value == ""):
                    param[propname][suffix] = value
            else:
                ep("invalid type " + keytype)

        # Security.Credential#ftp_preset1~3はPWECプロセスで通知するため、除外する
        if any(key.startswith("Security.Credentia") for key in keys):
            for key in list(param["Security.Credential"].keys()):
                if key.startswith("ftp_preset"):
                    del param["Security.Credential"][key]

        msg = {
            "msgid": self.get_msgid(),
            "method": "SVNS.notify.property.value.changed",
            "param": param,
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": "SVNS"
        }
        self.send(msg)

    def _send_notify_property_erroroccurred(self, param):
        """ errorが発生した内部DBキーを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
        
           for examples.
        param = {
                    {
                "<savona property name00>":{
                    "code":"<error code>",
                    "message":"<something message>",
                    }
                },
                {
                "<savona property name01>":{
                    "code":"<error code>",
                    "message":"<something message>",
                    }
                },
                ...
            }
        """
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.property.erroroccurred",
            "param" : param
            }
        self.send(msg)

    def _send_notify_process_started(self, param):
        """ 各clientで実行開始したprocess nameを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
        
           for examples.
        param = {
            "<method name>":"<process id>",
            "<method name>":"<process id>",
            ...
            }
        """
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.started",
            "param" : param
            }
        self.send(msg)

    def _send_notify_process_completed(self, param):
        """ 各clientで実行完了したprocess nameを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
        
           for examples.
        param = {
            "method":"<method name>",
            "id":"<process id>",
            "result":"<something message>",
            }
        """
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.completed",
            "param" : param
            }
        self.send(msg)

    def _send_notify_process_erroroccurred(self, param):
        """ 各clientで実行中のprocessでerrorが発生したprocess nameを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
        
           for examples.
        param = {
            "method":"<method name>",
            "id":"<process id>",
            "code":"<error code>",
            "message":"<something message>",
            }
        """
        param["code"] = "5001" # InternalError
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.erroroccurred",
            "param" : param
            }
        self.send(msg)

    def _send_notify_process_aborted(self, param):
        """ 各clientで実行中のprocessでabortされたprocess nameを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
        
           for examples.
        param = {
            "<method name>":"<process id>",
            "<method name>":"<process id>",
            ...
            }
        """
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.aborted",
            "param" : param
            }
        self.send(msg)

    def _send_notify_process_updated(self, param):
        """ 各clientで実行中のprocessで更新されたprocess nameを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            param: param keyに設定したいvalue
                   propertiesはSavona仕様書で規定された構造
        
           for examples.
        param = {
                "method" : "<Property key name>",
                "id": "<Process ID of 'method'>",
                "properties": "<dict>"
            }
        """
        msg = {
            "msgid" : self.get_msgid(), 
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.updated",
            "param" : param
            }
        self.send(msg)

    def _send_notify_capabilities_changed(self, keys):
        """ 変更した内部DBキーを指定して、Savona server 経由でnotifyを送信する
        
        Args:
            keys: list 変更した内部DBのキー名 '#'が付いていてもOK
        
        """

        # running such a complex code like _send_notify_property_value_changed 
        # is time consuming
        propname_suffix_split_re = re.compile("#|$")
        uniq_keys = list(set([propname_suffix_split_re.split(key)[0] for key in keys]))
        
        msg = {
            "msgid": self.get_msgid(),
            "method": "SVNS.notify.capabilities.changed",
            "param": uniq_keys,
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": "SVNS"
        }
        self.send(msg)

    def set_properties(self, msg, is_update=True):
        """ 他の client から呼ばれる set_properties のハンドラ 継承先のクラスでオーバーライド推奨 """
        result = self._set_properties(msg["param"], is_update)
        
        if result == True:
            return self.make_response(msg)
        else:
            return self.make_response(msg, True,
                "set_properties failed " + str(msg["param"]))

    # key_listにあるkeyのいずれか一つがvalid_keyに含まれていればTrue
    def is_exist_keys(self, valid_key, key_list):
        for key in key_list:
            if key in valid_key:
                return True
        return False

    def default_method_handler(self, msg):
        """ client へのコマンド実行時、対応するハンドラがない場合のデフォルト呼び出し関数 """
        pass

    def ping(self, msg):
        """ COMN.ping のハンドラ """
        res = self.make_response(msg)
        res["result"]["process_id"] = str(os.getpid())
        return res

    def is_external_wa(self):
        """ dbのwa.ModelIdをもとにWAが外付けか内蔵かを判別する
        Args:
            無し
        
        Returns:
            WA外付けの場合 True
            WA内蔵の場合 False
        """
        # get ModelId from db.
        key = "wa.ModelId"
        param = self._get_properties([key])
        model_name = param.get(key)

        # Is match model_name?
        if isinstance(model_name, str):
            return model_name.startswith(("WA100","FS7DOC"))
        else:
            return False

    def is_ModelId(self, mlist):
        """ dbのwa.ModelIdがmlistに含まれているか判別する
        Args:
            mlist: list 判定したいModelId
        
        Returns:
            mlistに含まれている場合 True
            mlistに含まれていない場合 False
        """
        # get ModelId from db.
        key = "wa.ModelId"
        param = self._get_properties([key])
        model_id = param.get(key)

        # Is match model_name?
        if isinstance(model_id, str):
            return model_id in mlist
        else:
            return False
        
    def get_process_id(self, client_api, retkey='process_id'):
        """ Client API 名からSavona server に伝える process id(default)を返す
        Args:
            client_api: str API名
            retkey: str 戻値として欲しいkeyを指定(default process_id)

        Returns:
            retkeyに対応する value が見つかった場合 その文字列
            見つからなかった場合 None
        """
        sql = "select " + retkey + " from process_id where client_api = ?"
        record = self.get_db().execute(sql, (client_api,)).fetchone()
        ret = None

        if record is not None:
            ret, = record

        return ret

    def init_proc_dict(self, dict):
        """
        Args:
            dict: dict {"<process_name>":{"client_api":"<client_api>"}}
        Returns:
                引数dictに{"method":"<savona method name>", "process_id":"<process_id>"}を追加する
        """
        for param in list(dict.values()):
            param["method"]     = self.get_process_id(param.get("client_api"), "method")
            param["process_id"] = self.get_process_id(param.get("client_api"))

    def abort_process(self, msg):
        """ 実行中のprocessを中断する
            clientに対応するハンドラがない場合のデフォルト呼び出し関数
                    各clientはoverrideして実装する
        Args:    
                        msg: {"param":{
                      "proc_id":"<process_id>" # 中断したいprocessのID
                                  }
                             }

        Returns:
             None:

        """
        self.send(self.make_response(msg, True, "abort.process failed"))


    def is_hostname_valid(self, hostname, max_length):
        """ ホスト名が有効かを返す
            WebUI base.js の valueIsHostname() と同等の処理
        Args:
            hostname: ホスト名の文字列
            max_length: ホスト名の最大文字数
        
        Returns:
            True： 有効
            False: 無効
        """
        # maxは正規表現の最大繰り返し数
        # 先頭・最終文字を含まないので2マイナスする
        if max_length < 0:
            ep("is_hostname_valid: invalid max_length: " + str(max_length))
            return False
        elif max_length < 2:
            max = 0
        else:
            max = max_length - 2

        if not re.match("^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0," + str(max) + "}[a-zA-Z0-9])?$", hostname):
            ep("invalid hostname: " + hostname)
            return False
        
        return True

    def is_hostname_FQDN(self, hostname):
        """ ホスト名がFQDN(Fully Qualified Domain Name)かを返す
            WebUI base.js の valueIsFQDN() と同等の処理
        Args:
            hostname: ホスト名の文字列
        
        Returns:
            True： FQDNである
            False: FQDNでない
        """

        if not client.prog_ipv4addr_fqdn.match(hostname):
            ep("invalid FQDN: " + hostname)
            return False
        
        return True

    def is_ipv4addr(self, param):
        """ 引数がIPV4 Address形式かを返す
            WebUI base.js の valueIsFQDN() と同等の処理
        Args:
            param: チェック対象の文字列
        
        Returns:
            True： IPV4 Addressである
            False: IPV4 Addressでない
        """

        if not client.prog_ipv4addr.match(param):
            ep("invalid ipv4 address: " + param)
            return False
        
        return True


    def is_hostname_empty(self, hostname):
        """ ホスト名が空かを返す
            WebUI base.js の valueIsEmpty() と同等の処理
        Args:
            hostname: ホスト名の文字列
        
        Returns:
            True： 空である
            False: 空でない
        """

        if hostname == "":
            lp("hostname is empty" + hostname)
            return True
        
        return False


    def is_datetime_valid(self, datetimestr):
        """ 日付が有効かを返す
            WebUI model.js の wa.modelClasses["year"].validate() と同等の処理
        Args:
            datetimestr: 日付の文字列
        
        Returns:
            True： 有効である
            False: 有効でない
        """

        datestr = datetimestr[0:10]
        dateint = int(re.sub('[-T:]', '', datetimestr[0:19]))

        # ISO 8601 フォーマットの年月日時分秒かどうかの確認。
        # 【例】2017-05-01T03:49:34 
        iso8601re_rough = r"^([\+-]?\d{4}(?!\d{2}\b))((-?)((0[1-9]|1[0-2])(\3([12]\d|0[1-9]|3[01]))?|W([0-4]\d|5[0-2])(-?[1-7])?|(00[1-9]|0[1-9]\d|[12]\d{2}|3([0-5]\d|6[1-6])))([T\s]((([01]\d|2[0-3])((:?)[0-5]\d)?|24\:?00)([\.,]\d+(?!:))?)?(\17[0-5]\d([\.,]\d+)?)?([zZ]|([\+-])([01]\d|2[0-3]):?([0-5]\d)?)?)?)?$"

        # http://regexlib.com/REDetails.aspx?regexp_id=3344
        # ISO 8601 フォーマットの年月日かどうかの確認。31日がある月か、うるう年かどうかのチェックを行う。
        # 【例】2000-01-31 [OK] 2020-02-29 [OK]
        #       2019-11-31 [NG] 2019-02-29 [NG]
        iso8601re_date = r"^(?:(?=[02468][048]00|[13579][26]00|[0-9][0-9]0[48]|[0-9][0-9][2468][048]|[0-9][0-9][13579][26])\d{4}(?:(-|)(?:(?:00[1-9]|0[1-9][0-9]|[1-2][0-9][0-9]|3[0-5][0-9]|36[0-6])|(?:01|03|05|07|08|10|12)(?:\1(?:0[1-9]|[12][0-9]|3[01]))?|(?:04|06|09|11)(?:\1(?:0[1-9]|[12][0-9]|30))?|02(?:\1(?:0[1-9]|[12][0-9]))?|W(?:0[1-9]|[1-4][0-9]|5[0-3])(?:\1[1-7])?))?)$|^(?:(?![02468][048]00|[13579][26]00|[0-9][0-9]0[48]|[0-9][0-9][2468][048]|[0-9][0-9][13579][26])\d{4}(?:(-|)(?:(?:00[1-9]|0[1-9][0-9]|[1-2][0-9][0-9]|3[0-5][0-9]|36[0-5])|(?:01|03|05|07|08|10|12)(?:\2(?:0[1-9]|[12][0-9]|3[01]))?|(?:04|06|09|11)(?:\2(?:0[1-9]|[12][0-9]|30))?|(?:02)(?:\2(?:0[1-9]|1[0-9]|2[0-8]))?|W(?:0[1-9]|[1-4][0-9]|5[0-3])(?:\2[1-7])?))?)$"

        rough_result = re.match(iso8601re_rough, datetimestr)
        date_result = re.match(iso8601re_date, datestr)

        # 設定可能範囲の下限はWAの仕様
        # 設定可能範囲の上限はカメラの仕様の方が大きいため、余裕をもって2037年までとする。
        if (rough_result and date_result
            and (dateint >= 20130101000000) and (dateint < 20380101000000)):
            return True
        else:
            return False
