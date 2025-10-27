from wa.util import lp, ep, get_size, get_handle, is_resumable_url, db_tls_instance, is_model_id
from wa.url import get_url_info
from wa.handle_partial import *
from base import *
import ftplib
import datetime
import socket
import ssl
import os
import subprocess
import traceback
import time
import shutil
import re
import json
from wa.handle_original import file_original_filereader
from urllib.request import urlopen
from urllib.error import URLError
import codecs

## add options, base is from _ssl
from enum import IntFlag as _IntFlag
import _ssl
_IntFlag._convert_(
    'Options', __name__,
    lambda name: name.startswith('OP_'),
    source=_ssl)
## add end

## 証明書ファイル名.
ca_cert_file = "cacert.pem"

## 証明書リストパス名.
ca_cert_list_path = os.path.abspath(os.path.dirname(__file__)) + "/" + ca_cert_file

## 証明書出力先ディレクトリ名.
ca_cert_output_dir = "/tmp/wa"

## 失効証明書リスト最大数.
max_crl_urls = 4

re_part_ipaddr = re.compile("^(?:[0-9]{1,3}\.){2}[0-9]{1,3}$") # matches XXX.YYY.ZZZ
re_valid_character = re.compile("[A-Za-z0-9\.-]")

NO_ERROR = 0
RES_INIT_SIZES_SUCCESS = "Success"
RES_INIT_SIZES_ERR = "Error"
RES_INIT_SIZES_ERR_FAILED_ACCESS_SOURCE = "Error(Failed to access source)"
SUPPORT_UPLOAD_HIGH_RATE_MODELS = ["LYNX", "COUGAR", "OCELOT"]

# アクセスログID.EMMAの以下にて定義されている.
# Etools-AccessLogID_231H/export/AccessLog_id.h
# WMからは参照できないため、ftp.pyで保存するアクセスログのIDを以下に定義する.
ACCLID_306_FTPS_CERT_VERIFY_ERROR = int("0x2050000A", 16)
ACCLID_307_FTPS_CERT_VERIFY_ERROR_TIME = int("0x2051000A", 16)
ACCLID_308_FTP_SUCCESS_HOSTNAME = int("0x2050000B", 16)
ACCLID_309_FTP_SUCCESS_PORT = int("0x2050000C", 16)
ACCLID_310_FTP_SUCCESS_TIME = int("0x2051000C", 16)
ACCLID_311_FTP_FAILURE_HOSTNAME = int("0x2050000D", 16)
ACCLID_312_FTP_FAILURE_PORT = int("0x2050000E", 16)
ACCLID_313_FTP_FAILURE_TIME = int("0x2051000E", 16)
ACCLID_314_FTP_TRANSFER_SUCCESS = int("0x2050000F", 16)
ACCLID_315_FTP_TRANSFER_SUCCESS_TIME = int("0x2051000F", 16)
ACCLID_316_FTP_TRANSFER_FAILURE = int("0x20500010", 16)
ACCLID_317_FTP_TRANSFER_FAILURE_TIME = int("0x20510010", 16)
ACCLID_318_FTPS_SUCCESS_HOSTNAME = int("0x20500011", 16)
ACCLID_319_FTPS_SUCCESS_PORT = int("0x20500012", 16)
ACCLID_320_FTPS_SUCCESS_TIME = int("0x20510012", 16)
ACCLID_321_FTPS_FAILURE_HOSTNAME = int("0x20500013", 16)
ACCLID_322_FTPS_FAILURE_PORT = int("0x20500014", 16)
ACCLID_323_FTPS_FAILURE_TIME = int("0x20510014", 16)
ACCLID_324_FTPS_TRANSFER_SUCCESS = int("0x20500015", 16)
ACCLID_325_FTPS_TRANSFER_SUCCESS_TIME = int("0x20510015", 16)
ACCLID_326_FTPS_TRANSFER_FAILURE = int("0x20500016", 16)
ACCLID_327_FTPS_TRANSFER_FAILURE_TIME = int("0x20510016", 16)
ACCLID_328_FTP_TRANSFER_CONTENTS = int("0x20500017", 16)

## 拡張FTP_TLSクラス.
class FTP_TLS_EX(ftplib.FTP_TLS):
    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param host ホスト名.
    #  @param user ユーザ名.
    #  @param passwd パスワード.
    #  @param acct 課金情報.
    #  @param keyfile 秘密鍵.
    #  @param certfile 証明書チェーンファイル名(.
    #  @param timeout タイムアウト時間.
    #  @param setting_id セッティングID.
    #  @param extra_cert_str FTP証明書.
    #  @param ftp_check_cert 証明書チェック可否.
    #  @return なし.
    ssl_version = ssl.PROTOCOL_TLS
    SUPPORT_CIPHERS = "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-ECDSA-AES256-SHA384:ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-SHA384:DHE-RSA-AES256-GCM-SHA384:DHE-RSA-AES256-SHA256:DHE-RSA-AES256-CCM:DHE-DSS-AES256-GCM-SHA384:DHE-DSS-AES256-SHA256:ECDHE-ECDSA-AES128-CCM:ECDHE-ECDSA-AES128-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-SHA256:DHE-RSA-AES128-SHA256:DHE-RSA-AES128-CCM:DHE-DSS-AES128-GCM-SHA256:DHE-DSS-AES128-SHA256:ECDHE-ECDSA-AES256-SHA:ECDHE-RSA-AES256-SHA:DHE-RSA-AES256-SHA:DHE-DSS-AES256-SHA:ECDHE-ECDSA-AES128-SHA:ECDHE-RSA-AES128-SHA:DHE-RSA-AES128-SHA:DHE-DSS-AES128-SHA:AES128-SHA"
    def __init__(self, host='', user='', passwd='', acct='', keyfile=None,
            certfile=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT,
            # added args
            setting_id=None, extra_cert_str=None, ftp_check_cert=None):
        import uuid
        self.cert_reqs = ssl.CERT_NONE
        if not isinstance(setting_id, int) or setting_id < 1:
            raise Exception("invalid setting_id")
        self.setting_id = setting_id
        self.extra_cert_str = extra_cert_str
        self.ftp_check_cert = ftp_check_cert
        self.crl_verified = False

        self.uuid_str = str(uuid.uuid1())
        lp("FTP_TLS_EX uuid: " + self.uuid_str)

        ftplib.FTP_TLS.__init__(self, host, user, passwd, acct, keyfile, certfile, timeout)

    ## デストラクタ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __del__(self):
        ca_file = self.get_ca_file()
        if os.path.exists(ca_file):
            os.remove(ca_file)
        ca_path = self.get_ca_path()
        if os.path.exists(ca_path):
            shutil.rmtree(ca_path, True)

    ## セキュアコントロール接続処理.
    #  @param self オブジェクトポインタ.
    #  @return サーバーへの文字列送信結果.
    def auth(self):
        if isinstance(self.sock, ssl.SSLSocket):
            raise ValueError("Already using TLS")
        if self.ssl_version == ssl.PROTOCOL_TLSv1 or self.ssl_version == ssl.PROTOCOL_TLS:
            resp = self.voidcmd('AUTH TLS')
        else:
            resp = self.voidcmd('AUTH SSL')
        self.make_ca_file()
        self.sock = ssl.wrap_socket(sock=self.sock, keyfile=self.keyfile, certfile=self.certfile,
            cert_reqs=self.cert_reqs, ca_certs=self.get_ca_file(),
            ssl_version=self.ssl_version, ciphers=self.SUPPORT_CIPHERS, options=Options.OP_NO_TLSv1_3)
        if self.ftp_check_cert:
            if (not self.check_san(self.sock)):
                self.check_cn(self.sock)
            self.check_crl(self.sock)
        self.file = self.sock.makefile(mode='rb')
        return resp

    ## コマンド送信処理.
    #  @param self オブジェクトポインタ.
    #  @param cmd 送信コマンド.
    #  @param rest 送信コマンド引数.
    #  @return conn:データ.
    #  @return size:サイズ.
    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            self.make_ca_file()
            #self.sock.context - the context is created by SSLContext(ssl_version) in function ssl.wrap_socket().
            context = self.sock.context
            context.verify_mode = self.cert_reqs
            if self.get_ca_file():
                context.load_verify_locations(self.get_ca_file())
            if self.certfile:
                context.load_cert_chain(self.certfile, self.keyfile)
            context.set_ciphers(self.SUPPORT_CIPHERS)
            context.options |= Options.OP_NO_TLSv1_3
            conn = context.wrap_socket(sock=conn, session=self.sock.session)
            if self.ftp_check_cert:
                if (not self.check_san(conn)):
                    self.check_cn(conn)
                self.check_crl(conn)
        return conn, size

    ## 証明書要求フラグ設定処理.
    #  @param self オブジェクトポインタ.
    #  @param req 証明書要求フラグ.
    #  @return なし.
    def set_cert_reqs(self, req):
        self.cert_reqs = req

    ## 証明書ファイル名取得処理.
    #  @param self オブジェクトポインタ.
    #  @param ext ファイル拡張子(デフォルトはpem).
    #  @return 証明書ファイル名.
    def get_ca_file(self, ext = "pem"):
        return ca_cert_output_dir + "/" + self.uuid_str + "." + ext

    ## 証明書ファイル作成処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def make_ca_file(self):
        ca_file = self.get_ca_file()
        if not os.path.exists(ca_file):
            cert_str = None
            sql = "select certificate from certificates where setting_id = ? and temporary = 0;"

            # データベースを取得する.
            db = db_factory()

            # sqlに記述したSQLコマンドを実行する.
            data = db.execute(sql, (self.setting_id,)).fetchall()

            if isinstance(data, list) and len(data) > 0:
                cert_str = data[0][0]

            # データベースをクローズする.
            db.close()

            with open(ca_file, "wb") as fh:
                # cert string from db table 'certificates'
                if cert_str is not None:
                    if isinstance(cert_str,bytes):
                        fh.write(cert_str)
                        fh.write(b"\n")
                    elif isinstance(cert_str,str):
                        fh.write(cert_str.encode())
                        fh.write(b"\n")
                # cert string from upload_setting
                if self.extra_cert_str is not None:
                    if isinstance(self.extra_cert_str,bytes):
                        fh.write(self.extra_cert_str)
                        fh.write(b"\n")
                    elif isinstance(self.extra_cert_str,str):
                        fh.write(self.extra_cert_str.encode())
                        fh.write(b"\n")

            os.system("cat " + ca_cert_list_path + " >> " + ca_file)
        else:
            lp("cert file already created")

    ## 証明書ファイルパス名取得処理.
    #  @param self オブジェクトポインタ.
    #  @return 証明書ファイルパス名.
    def get_ca_path(self):
        return ca_cert_output_dir + "/" + self.uuid_str

    ## 証明書ファイルパス作成処理.
    #  @param self オブジェクトポインタ.
    #  @return True:成功 / False:失敗.
    def make_ca_path(self):
        ca_path = self.get_ca_path()
        if not os.path.exists(ca_path):
            os.mkdir(ca_path)
            return True
        return False

    ## 認証ホスト名チェック処理.
    #  @param self オブジェクトポインタ.
    #  @param certhost 認証ホスト名.
    #  @param host ホスト名.
    #  @return True:一致 / False:不一致.
    def check_cn_core(self, certhost, host):
        if isinstance(certhost, str):
            # Unicodeの文字列をUTF-8の文字コードのASCII文字列に変換する.
            certhost = certhost
        if isinstance(host, str):
            # Unicodeの文字列をUTF-8の文字コードのASCII文字列に変換する.
            host = host

        #
        # this impl does NOT support 'rfc6125 sec. 6.4.3-3' and punycode
        #

        if certhost == host and len(certhost) > 0:          # matched string
            return True
        elif (certhost.startswith("*.")                     # rfc6125 sec. 6.4.3-1
              and host[host.find("."):] == certhost[1:]     # rfc6125 sec. 6.4.3-2
              and certhost.count(".") >= 2                  # certhost must have at least two '.'
              and not re_part_ipaddr.match(certhost[2:])):  # certhost is not IPv4 addr
            return True

        return False

    ## 接続先ホスト名チェック処理.
    #  @param self オブジェクトポインタ.
    #  @param sock ソケット.
    #  @return なし(不一致の場合は例外発生).
    # code from https://wiki.python.org/moin/SSL
    def check_cn(self, sock):
        # 接続先から証明書を取得する.
        cert = sock.getpeercert()

        for field in cert["subject"]:
            if field[0][0] == "commonName":
                certhost = field[0][1]
                if not self.check_cn_core(certhost, self.host):
                    raise ssl.SSLError("Host name '%s' doesn't match certificate host '%s'"
                            % (self.host, certhost))


    ## check if string is valid character of domain name.
    #  @param self  object pointer.
    #  @param s  cert host in san.
    #  return true: match / false: mismatch.
    def is_valid_character(self, s):
        for c in s:
            if (not re_valid_character.match(c)):
                return False

        return True

    ## Host name check processing.
    #  @param self  object pointer.
    #  @param certhost  authentication host name in SAN.
    #  @ param host  hostname
    #  return true: match / false: mismatch.
    def check_san_core(self, certhost, host):
        if isinstance(certhost, str):
            certhost = certhost
        if isinstance(host, str):
             host = host

        if (certhost == None or host == None or len(certhost) == 0 or len(host) == 0):
            return False

        if (certhost == host):          # matched string
            return True
        elif (certhost.startswith("*.")                     # rfc6125 sec. 6.4.3-1
              and host[host.find("."):] == certhost[1:]     # rfc6125 sec. 6.4.3-2
              and certhost.count(".") >= 2                  # certhost must have at least two '.'
              and self.is_valid_character(certhost[1:])     # certhost must must be valid characters
              and not re_part_ipaddr.match(certhost[2:])):  # certhost is not IPv4 addr
            return True

        return False

    ## check if hostname is in san
    #  @param self  object pointer.
    #  @param sock  socket
    #  return True: hostname in san / return False: hostname not in san
    def check_san(self, sock):
        is_matched = False
        try:
            cert = sock.getpeercert()
            for field in cert['subjectAltName']:
                certhost = field[1]
                if (self.check_san_core(certhost, self.host)):
                    is_matched = True
                    break
        except:
            pass

        return is_matched

    ## 失効証明書リスト取得処理.
    #  @param self オブジェクトポインタ.
    #  @param cert 証明書.
    #  @param cert_format 証明書形式.
    #  @return 失効証明書リスト.
    def get_crl_urls(self, cert, cert_format = "PEM"):
        p = subprocess.Popen(["openssl", "x509", "-noout", "-text", "-inform", cert_format],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output, _ = p.communicate(input=cert)

        urls = []
        if p.returncode == 0:
            is_in_crt_line = False
            prefix_spaces = ""
            crl_dp_str = "X509v3 CRL Distribution Points:"

            if not isinstance(output,str):
                output = output.decode()
            for line in output.split("\n"):
                if crl_dp_str in line:
                    space_num = line.find(crl_dp_str)
                    prefix_spaces = ("%" + str(space_num) + "s") % ""
                    is_in_crt_line = True
                elif is_in_crt_line == True and len(line) > 0 and line.rfind(prefix_spaces) == 0:
                    is_in_crt_line = False

                if is_in_crt_line:
                    if line.find("URI:http://") >= 0:
                        urls.append(line.strip()[4:])
        else:
            raise ssl.SSLError("Invalid cert data from server " + self.host)

        return urls[:max_crl_urls]

    ## 失効証明書取得処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return 失効証明書.
    def dl_crl(self, url):
        return urlopen(url).read()

    ## 証明書失効チェック処理.
    #  @param self オブジェクトポインタ.
    #  @param cert 証明書.
    #  @param i 失効証明書リストのインデックスNo..
    #  @param crl_url 失効証明書URL.
    #  @return True:有効 / False:失効.
    def check_crl_core(self, cert, i, crl_url):
        ca_path = self.get_ca_path()
        crl_file = ca_path + "/" + str(i) + ".pem"
        lp("crl: " + crl_url + " -> " + crl_file)

        with open(crl_file, "wb") as fh:
            try:
                data = self.dl_crl(crl_url)
                fh.write(data)
            except URLError as e:
                ep(str(e))
                return False

        # get hash of CRL
        command = ["openssl", "crl", "-hash", "-noout", "-in", crl_file]
        p = subprocess.Popen(command, stdout=subprocess.PIPE)
        output, _ = p.communicate()
        if not isinstance(output,str):
            output = output.decode()
        if p.returncode != 0:
            # DER encoded CRL?
            command = ["openssl", "crl", "-hash", "-noout", "-inform", "DER", "-in", crl_file]
            p = subprocess.Popen(command, stdout=subprocess.PIPE)
            output, _ = p.communicate()
            if not isinstance(output,str):
                output = output.decode()
            if p.returncode != 0:
                raise ssl.SSLError("Cannot get hash of CRL")

        # convert cert format to PEM, whether it is DER or PEM.
        temp_crl_file = crl_file + ".temp"
        shutil.move(crl_file, temp_crl_file)
        command = ["openssl", "crl", "-in", temp_crl_file, "-outform", "PEM", "-out", crl_file]
        p = subprocess.Popen(command)
        p.communicate()
        os.remove(temp_crl_file)
        if p.returncode != 0:
            raise ssl.SSLError("Cannot convert CRL from DER to PEM")

        # create symlink of CRL
        crl_symlink_file = crl_file[:crl_file.rfind("/")+1] + output.strip() + ".r0"
        p = subprocess.Popen(["ln", "-fs", crl_file, crl_symlink_file])
        p.communicate()
        if p.returncode != 0:
            raise ssl.SSLError("Cannot create symlink of CRL")

        # convert cert format from DER to PEM and store to the specific dir.
        #server_cert_file = ca_cert_output_dir + "/" + self.uuid_str + "_server.crt"
        server_cert_file = ca_path + "/server.crt"
        if not os.path.exists(server_cert_file):
            p = subprocess.Popen(["openssl", "x509", "-inform", "DER",
                "-outform", "PEM", "-out", server_cert_file],
                stdin=subprocess.PIPE, stderr=subprocess.STDOUT)
            output, _ = p.communicate(cert)
            if p.returncode != 0:
                ep(output)
                raise ssl.SSLError("Error during converting server cert format")

        # now we can verify the server cert with CRL check
        p = subprocess.Popen(["openssl", "verify", "-crl_check",
            "-CAfile", self.get_ca_file(), "-CApath", ca_path, server_cert_file],
            stderr=subprocess.STDOUT)
        output, _ = p.communicate()
        if p.returncode != 0:
            ep(output)
            raise ssl.SSLError("Cannot verify the server cert")

        return True

    ## 証明書失効チェック処理.
    #  @param self オブジェクトポインタ.
    #  @param sock ソケット.
    #  @return 失効時は例外発生.
    def check_crl(self, sock):
        cert = sock.getpeercert(True)
        crl_urls = self.get_crl_urls(cert, "DER")

        if crl_urls.count == 0:
            raise ssl.SSLError("No CRL URL found in the cert.")

        self.make_ca_path()
        for i, crl_url in enumerate(crl_urls):
            if self.check_crl_core(cert, i, crl_url):
                # verification successed
                self.crl_verified = True
                return
        raise ssl.SSLError("Could not fetch CRL")

## 転送進捗管理クラス.
# manages transfer progress
class transfer_url_progress(object):
    # PMファイルの読込用一時領域(エントリ情報)
    PM_R_TMP_PATH_HTTP = "http://localhost/SD/General/Sony/tmp/R/"

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param urls 転送元ファイルリスト.
    #  @param transferred_bytes_list 転送済サイズリスト.
    #  @param status 初期状態.
    #  @return なし.
    def __init__(self, urls, transferred_bytes_list, status):
        self.urls = []
        self.local_sizes = {}
        self.remote_sizes = {}
        self.remote_finishes = {}
        self.remote_unresumable = False
        self.initial_transferred_bytes = 0
        self.initial_status = status

        # 転送元リストを設定する.
        self.urls = urls

        # 転送済の合計サイズを求める.
        for tbl in transferred_bytes_list:
            self.initial_transferred_bytes += tbl

    ## サイズ情報初期設定処理.
    #  @param self オブジェクトポインタ.
    #  @param local_func 転送元ファイルサイズ取得処理.
    #  @param remote_func サーバー側ファイルサイズ取得処理.
    #  @param path_list 転送元ファイルURLリスト.
    #  @param transferred_bytes_list 転送済サイズリスト.
    #  @return なし.
    # ※self.urlsでのループが何箇所も出てくるがまとめた方が高速化できるのでは？
    def init_sizes_finishes(self, local_func, remote_func, path_list, transferred_bytes_list):
        # 転送ファイル毎の終了フラグ辞書を初期化する※.
        for url in self.urls:
            self.remote_finishes[url] = False

        try:
            self.init_local_sizes(local_func, path_list)
            if sum(self.local_sizes.values()) == 0:
                lp("File does not exist")
                return RES_INIT_SIZES_ERR_FAILED_ACCESS_SOURCE
        except Exception as e:
            ep(str(e))
            if str(e) == EXCEPT_MSG_FAILED_HTTP_GET_FILE_HANDLE:
                return RES_INIT_SIZES_ERR_FAILED_ACCESS_SOURCE
            else:
                return RES_INIT_SIZES_ERR

        # サーバー側ファイルサイズ辞書を初期化する※.
        self.init_remote_sizes(remote_func, transferred_bytes_list)

        # 前回の状態がSTATUS_ERROR、STATUS_ABORTED、STATUS_TRANSFERRINGの場合は転送再開とする.
        # status code starts with 3 or 4 should resume
        is_resumable_status = str(self.initial_status)[0] \
            in [str(STATUS_ERROR)[0], str(STATUS_ABORTED)[0], str(STATUS_TRANSFERRING)[0]]

        lp("initial status:" + str(self.initial_status) + " / resumable status:" + str(is_resumable_status))

        # ファイル毎の終了フラグ辞書を設定する※.
        for url in self.urls:
            if url in self.local_sizes:
                lp("local size:" + str(self.local_sizes[url]) + " / remote size:" + str(self.remote_sizes[url]))

                # 転送元とサーバー側のファイルサイズが同じ場合は転送終了とする.
                if self.local_sizes[url] == self.remote_sizes[url]:
                    lp("local size == remote size")
                    self.set_finished(url)
                    # ※上記条件の処理ならば"self.remote_finishes[url] = True"でよいのでは？

                # 対象ファイルがPM、且つ、ファイルなしである場合
                elif self.is_pm_no_file(url):
                    lp("no pm file:" + url)
                    self.set_finished(url, True)

                # 対象ファイルがPMの場合
                elif self.is_pm(url):
                    lp("pm file to re-upload:" + url)
                    self.remote_sizes[url] = 0

                # 転送元よりサーバー側ファイルサイズが大きい場合はサーバー側ファイルサイズを0とする.
                elif self.local_sizes[url] < self.remote_sizes[url]:
                    ep("strange local vs remote size on url %s : %d vs %d" \
                        % (url, self.local_sizes[url], self.remote_sizes[url]))
                    self.remote_sizes[url] = 0

        # 全ファイル転送済の場合.
        if self.is_all_finished():
            # 転送済みの合計サイズが0の場合.
            if self.initial_transferred_bytes == 0:
                lp("all files were already uploaded and this job is not retry -> all re-upload")

                # 全ファイルを未転送状態にする.
                for url in self.urls:
                    # ファイルなしのPM以外の場合に未転送に設定する
                    self.reset_transfer_other_than_no_file_pm(url)
            # 転送済みの合計サイズが0より大きい場合
            elif self.initial_transferred_bytes > 0:
                lp("all files were already uploaded and this job is retry")
                remote_sum = 0

                # サーバー側のファイルサイズを順次加算し、転送済みの合計サイズになったら以降のファイルは未転送状態にする(ファイルなしのPM以外).
                for url in self.urls:
                    if remote_sum >= self.initial_transferred_bytes and self.reset_transfer_other_than_no_file_pm(url):
                        lp("  re-upload: " + url)
                    remote_sum += self.remote_sizes[url]

        # 転送再開でない場合.
        if is_resumable_status == False:
            lp("resume disabled because initial status = " + str(self.initial_status))

            # 全転送対象ファイルを未転送とする.
            for url in self.urls:
                # ファイルなしのPM以外の場合に未転送に設定する
                self.reset_transfer_other_than_no_file_pm(url)
        return RES_INIT_SIZES_SUCCESS

    ## ファイルなしのPM以外の場合に未転送に設定する処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True:未転送に設定 / False:未転送に未設定.
    def reset_transfer_other_than_no_file_pm(self, url):
        # 対象ファイルがPM、且つ、ファイルなしではない場合
        if not self.is_pm_no_file(url):
            self.remote_sizes[url] = 0
            self.remote_finishes[url] = False
            return True
        return False

    ## 転送元ファイルサイズ辞書初期化処理.
    #  @param self オブジェクトポインタ.
    #  @param func 転送元ファイルサイズ取得処理.
    #  @param path_list 転送元ファイルURLリスト.
    #  @return なし.
    def init_local_sizes(self, func, path_list = None):
        from_mediapro = False
        for url in self.urls:
            _, _, media, _, qparams = get_url_info(url)
            is_trim = "inFrame" in qparams and "outFrame" in qparams

            #転送高速化対応機種(LYNX", "COUGAR", "OCELOT")の本線転送ファイルの場合
            if is_model_id(SUPPORT_UPLOAD_HIGH_RATE_MODELS) and not is_trim and media in ("A", "B"):
                from_mediapro = True
            self.local_sizes[url] = func(url, False, path_list, from_mediapro=from_mediapro)

    ## MXFファイル以外の本線トリム転送判定処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True:本線トリム転送 / False:非本線トリム転送.
    def __is_main_trim_not_mxf(self, url):
        ret = False

        # URLを情報単位に切り分ける.
        _, _, media, path, qp = get_url_info(url)

        if media in ("A", "B") \
            and "inFrame" in qp and "outFrame" in qp \
            and not path.lower().endswith(".mxf"):
                ret = True

        return ret

    ## サーバー側ファイルサイズ辞書初期化処理.
    #  @param self オブジェクトポインタ.
    #  @param func サーバー側ファイルサイズ取得処理.
    #  @param transferred_bytes_list 転送済サイズリスト.
    #  @return なし.
    def init_remote_sizes(self, func, transferred_bytes_list):
        for url in self.urls:
            lp("url:" + str(url))

            # 転送の終了したURLはスキップする.
            if self.remote_finishes[url]:
                lp("skip finished url:" + url)
                continue

            # MXFファイル以外の本線トリム転送の場合はサーバー側のファイルサイズは0とする.
            if self.__is_main_trim_not_mxf(url): # FIXME: SCJ-39613 workaround
                lp("SCJ-39613 workaround: force remote size -> 0")
                self.remote_sizes[url] = 0

            # 再開不可フラグが立っていた場合はサーバー側のファイルサイズは0とする.
            elif self.remote_unresumable:
                lp("remote unresumable: force remote size -> 0")
                self.remote_sizes[url] = 0
            else:
                lp("get remote size")

                # サーバー側のファイルサイズを取得する.
                self.remote_sizes[url] = func(url)

            try:
                # 転送済サイズが0またはサーバー側のファイルサイズより大きい場合はサーバー側のファイルサイズは0とする.
                if transferred_bytes_list[self.urls.index(url)] == 0 or\
                    transferred_bytes_list[self.urls.index(url)] > self.remote_sizes[url]:
                    lp("transfer is STOR, clear transferred byte")
                    self.remote_sizes[url] = 0
            except Exception as e:
                lp("not transferred")
                self.remote_sizes[url] = 0

    ## ファイル毎のサーバー側ファイルサイズ取得処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return サーバー側ファイルサイズ.
    def get_remote_size(self, url):
        return self.remote_sizes[url]

    ## サーバー側ファイルサイズの合計取得処理.
    #  @param self オブジェクトポインタ.
    #  @return サーバー側ファイルサイズの合計.
    def get_remote_total(self):
        return sum(self.remote_sizes[url] for url in self.urls)

    ## 全体進捗率取得処理.
    #  @param self オブジェクトポインタ.
    #  @return 全体進捗率(%).
    def get_percentage(self):
        # 転送元サイズの合計を取得する.
        local_total = sum(self.local_sizes[url] for url in self.urls)

        # サーバー側サイズの合計を取得する.
        remote_total = sum(self.remote_sizes[url] for url in self.urls)

        # 進捗率(%)を返す.
        return int(remote_total * 100 / local_total)

    ## ファイル毎のサーバー側ファイルサイズ更新処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param amount 転送サイズ.
    #  @return なし.
    def inc_remote_size(self, url, amount):
        self.remote_sizes[url] += amount

    ## 転送の終了してないファイルのサーバー側ファイルサイズを初期化する処理.
    #  @param self オブジェクトポインタ.
    #  @param incl_finished 終了指示.
    #  @return なし.
    def reset_remote_sizes(self, incl_finished):
        for url in self.urls:
            if not self.remote_finishes[url] or incl_finished:
                self.remote_sizes[url] = 0

    ## 転送ファイルがPMか判定する処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True:PMファイル / False:PMファイル以外.
    def is_pm(self, url):
        # 対象ファイルがPMである場合
        if self.PM_R_TMP_PATH_HTTP in url:    return True
        return False

    ## 転送ファイルがPMでファイルなし状態か判定する処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True:発生 / False:未発生.
    def is_pm_no_file(self, url):
        # 対象ファイルがPM、且つ、ファイルなしの場合
        if self.is_pm(url) and self.local_sizes[url] == 0:    return True
        return False

    ## 転送終了設定処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param forced 強制設定指示.
    #  @return なし.
    def set_finished(self, url, forced = False):
        # 転送元とサーバー側のファイルサイズが同じ場合は転送終了とする.
        if self.local_sizes[url] == self.remote_sizes[url] or forced:
            self.remote_finishes[url] = True
            ep("url finished: " + url)
        else:
            ep("url " + url + " seems that the transfer did not finished: "
                + str(self.local_sizes[url]) + " vs " + str(self.remote_sizes[url]))

            # URLを情報単位に切り分ける.
            scheme, _, media, _, qp = get_url_info(url)

            # snip: if the URL is for clip of partial upload, always marked as finished
            if (scheme == "ftp" or media in ("A", "B")) \
                    and "inFrame" in qp and "outFrame" in qp:
                lp("exception case: marked as finished because the URL is for partial upload")
                self.remote_finishes[url] = True

    ## 転送ファイルの転送終了判定処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return True:転送終了 / False:転送未終了.
    def is_finished(self, url):
        return self.remote_finishes[url]

    ## 全ファイルの転送終了判定処理.
    #  @param self オブジェクトポインタ.
    #  @return True:全ファイルの転送終了 / False:未転送のファイル有り.
    def is_all_finished(self):
        return all(self.remote_finishes.values())

    ## 再開不可フラグ設定処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def set_unresumable_flag(self):
        self.remote_unresumable = True

## 転送処理基底(再開)クラス.
class transfer_worker_base_resume(transfer_worker_minimum):
# ---- To FTPサーバ データコネクション操作関連 ----
    ## 正常終了.
    URL_OK                 = 0
    ## データコネクション接続正常終了(Resumeなし).
    URL_OK_UNRESUME        = 1
    ## データコネクション接続正常終了(Resumeあり).
    URL_OK_RESUME          = 2
    ## エラー終了.
    URL_ERROR              = 3
    ## 450, 550エラーのため再開不可.
    URL_ERROR_SVR_UNRESUME = 4
# ---- その他 ----
    # 内部リトライカウント上限値
    ERR_THRESHOLD = 5

    ## 転送実行処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def run(self):
        lp("transfer start")

        # 転送エラー(True:発生 / False:未発生)
        transfer_error = False
        # 転送エラー種別 ※初期値はリトライ対象転送エラー
        error_type = STATUS_ERROR
        # URLごとの転送済みサイズリスト ※urls_jsonリストのindex順で格納される
        transferred_bytes_list = []
        is_support_high_rate_model = False

        # ファイル転送高速化対応機種の場合(LYNX,COUGAR,OCELOT)
        if is_model_id(SUPPORT_UPLOAD_HIGH_RATE_MODELS):
            is_support_high_rate_model = True

        # リトライ対象外エラー(True:発生 / False:未発生)
        # ※以下の場合には内部リトライを行わない
        #   ・転送ファイルのハンドル取得(ファイルアクセス)に失敗した場合
        #   ・FTPサーバとの通信異常の場合
        #   ・本体操作による本線転送モード解除の場合(X500/LYNX/Cougar/Ocelot)
        self.no_retry_err = False

        # URLリストからURLを順次読み出す.
        for i, url in enumerate(self.urllist):
            # 転送ファイルURLがUNICODEの場合.
            if type(url) == str:
               # Unicodeの文字列をUTF-8の文字コードのASCII文字列に変換する.
               self.urllist[i] = url

        # ファイル転送高速化対応機種(LYNX,COUGAR,OCELOT) and 進捗情報ファイル内に転送対象のIDがある場合
        if is_support_high_rate_model and self.transfer_jobid_in_progressinfo():
            transferred_bytes_list = self.get_transferred_bytes_list()

        # データベースに転送済サイズリストが登録されていた場合
        elif self.upload_setting["transferred_bytes_json"] != '':
            # データベースから転送済サイズリストを取得する.
            transferred_bytes_list = json.loads(self.upload_setting["transferred_bytes_json"])

        # 転送進捗管理クラスを生成する(初期状態はデータベースの前回状態から取得する).
        progress = transfer_url_progress(self.urllist,
                transferred_bytes_list,
                self.upload_setting["prev_status"])

        # データベースから再開情報を取得する.
        resume_info = self.upload_setting["resume_info"]

        # 再開情報が設定されていた場合は、文字列に変換する.
        if resume_info not in [None, "None", ""]:
            resume_info = codecs.decode(resume_info,'hex').decode().encode("latin-1")

        # FTPサーバーに接続する.
        if self.start_transfer():
            lp("connect FTP Server")

            result = self.auth()
            # FTPサーバーとコントロールコネクション接続する.
            if result == NO_ERROR:
                # 転送進捗管理クラスにサイズ情報を設定する.
                res_init_sizes = progress.init_sizes_finishes(get_size, self.get_transferred_size, self.urllist, transferred_bytes_list)
                if res_init_sizes != RES_INIT_SIZES_SUCCESS:
                    transfer_error = True
                    if res_init_sizes == RES_INIT_SIZES_ERR_FAILED_ACCESS_SOURCE:
                        error_type = STATUS_ERROR_NOFILE
                    # アクセスログ保存（FTP接続失敗）
                    lp("ACCL connect failed SIZE_INIT_FAILED")
                    self.send_access_log_ftp_connect(STATUS_ERROR_NOFILE)
                    # FTP接続に失敗した場合、前回ステータスを失敗に更新する
                    self.set_before_transfer_status_error()

                if not self.stopreq and not transfer_error:
                    # アクセスログ保存（FTP接続成功）
                    # FTP接続に成功した場合、前回ステータスを更新しない
                    self.send_access_log_ftp_connect(STATUS_COMPLETE)

                    # 前回転送済みサイズDB更新時の進捗率
                    current_percentage = 0
                    # エラー発生時の内部リトライカウンタ
                    error_count = 0

                    # 現在日時を取得し転送処理開始日時に設定する.
                    updated_time = datetime.datetime.today()

                    # 転送済サイズリストの要素数が転送ファイルリストより少ない場合は追加する.
                    for i, ul in enumerate(self.urllist):
                        try:
                            transferred_bytes_list[i]
                        except Exception:
                            transferred_bytes_list.append(0)

                    # データベース上の転送ファイル毎の転送済サイズを更新する.
                    self.update_transferred_bytes(transferred_bytes_list)

                    # データベース上の転送状態にSTATUS_TRANSFERRINGを設定する.
                    self.update_status(STATUS_TRANSFERRING)

                while not self.stopreq and not transfer_error:
                    transfer_error = False

                    # ファイル転送高速化対象機種では性能改善策として進捗情報管理をDBからファイルに変更する
                    if is_support_high_rate_model:
                        update_transferred_ = self.update_progress_info
                    else:
                        update_transferred_ = self.update_transferred_bytes

                    # ファイル転送処理ループ.
                    # 転送元URLリストから順次URLを読み出し転送を行う.
                    for url in self.urllist:
                        # 進捗情報ファイルはタイムスタンプの新旧で更新対象を判断しているが、
                        # タイムスタンプが同一時刻になってしまうタイミングが存在する。
                        # ・転送終了時に進捗情報ファイルを空にする時
                        # ・ファイル転送処理ループでループ２回目以降のファイルを送信時
                        # 同一時刻になった場合、古いファイルが読み取られ、進捗率表示が最新に更新されない 
                        # or レジューム転送に失敗する可能性がある。
                        # その対策として1秒のスリープを設ける。
                        time.sleep(1)

                        # 転送中フラグをFalseにする.
                        transferred = False

                        # 転送元URLのリスト内インデックスを取得する.
                        url_index = self.urllist.index(url)

                        # 転送元URLが転送終了していた場合.
                        if progress.is_finished(url):
                            lp("url " + url + " already transferred, I will skip this.")

                            # 以降の処理は行わずに次転送ファイルの処理に移行する.
                            continue

                        handle = None
                        try:
                            # FTPサーバーとデータコネクション接続する.
                            ret = self.start_url(url, self.urllist, transferred_bytes_list, progress.get_remote_size(url) ,url_index)

                            # FTPサーバーとデータコネクション接続できた場合.
                            if ret == self.URL_OK_RESUME or ret == self.URL_OK_UNRESUME:
                                offset = 0

                                # 転送コマンドがAPPE(追記)の場合はサーバー側ファイルサイズをオフセット値とする.
                                if ret == self.URL_OK_RESUME:
                                    offset = progress.get_remote_size(url)

                                # 転送元ファイルのハンドルを取得する.
                                handle = get_handle(url, offset, self.urllist, resume_info)

                                if handle:
                                    lp("got handle, starting from " + str(offset) + " bytes")
                                else:
                                    raise Exception(EXCEPT_MSG_FAILED_ACCESS_SOURCE)

                                # 再開情報を更新する.
                                handle_resume_info = None
                                if getattr(handle, "get_resume_info", None) != None:
                                    handle_resume_info = handle.get_resume_info()
                                    self.update_resume_info(handle_resume_info)
                                    resume_info = handle_resume_info
                            # FTPサーバーと接続できなかった場合.
                            else:
                                # 再開不可エラーの場合は転送進捗管理クラスの再開不可エラーフラグを設定する.
                                if ret == self.URL_ERROR_SVR_UNRESUME:
                                    progress.set_unresumable_flag()
                                transfer_error = True

                                # アクセスログ保存（FTP転送失敗）
                                self.send_access_log_ftp_transfer(STATUS_ERROR, url)
                                # FTP転送に失敗した場合、前回ステータスを失敗に更新する
                                self.set_before_transfer_status_error()

                                # 転送ファイル処理ループを抜ける.
                                break

                            # ファイル転送高速化のため最適化
                            chunksize = self.chunksize
                            read_ = handle.read
                            sendall_ = self.conn.sendall
                            inc_remote_size_ = progress.inc_remote_size
                            get_percentage_ = progress.get_percentage
                            today_ = datetime.datetime.today
                            get_remote_size_ = progress.get_remote_size

                            # データ送信ループ.
                            # 転送元ファイルから256KByteずつ順次読み出す.
                            for chunk in iter(lambda: read_(chunksize), ''):
                                if len(chunk) <= 0:
                                    break
                                time.sleep(0)

                                sendall_(chunk)

                                # 転送進捗管理クラスの転送ファイル毎のサーバー側ファイルサイズを更新する.
                                inc_remote_size_(url, len(chunk))

                                # 転送進捗管理クラスから進捗率(%)を取得する.
                                percentage = get_percentage_()

                                # 現在日時から前回取得日時を引き経過時間を取得する.
                                delta = today_() - updated_time

                                # 転送進捗管理クラスの転送ファイル毎のサーバー側ファイルサイズを取得し、転送ファイル毎の転送済サイズを更新する.
                                transferred_bytes_list[url_index]= get_remote_size_(url)

                                # 進捗率が変化していて、且つ前回より1秒以上経過しているか、転送実績がない場合.
                                if (current_percentage != percentage and delta.seconds >= 1) or not transferred:
                                    # 現在の進捗率を更新する.
                                    current_percentage = percentage

                                    updated_time = today_()

                                    update_transferred_(transferred_bytes_list)

                                # 転送中フラグがFalseの場合.
                                if not transferred:
                                    lp("First time transfer")

                                    # 転送中フラグをTrueにする.
                                    transferred = True

                                # 中止要求を受けていた場合はデータ送信ループを抜ける.
                                if self.stopreq:
                                    ep("user stop requested")
                                    break
                                # データ送信ループの先頭に戻る.

                            # 転送進捗管理クラスに転送ファイルの転送終了を設定する.
                            progress.set_finished(url)

                        except TransferHandleException as e:
                            lp("error transfer offset")

                            error_code = e.get()

                            if error_code is EXPT_ERR_OFFSET:
                                # 転送進捗管理クラスに転送ファイルの転送終了を設定する.
                                progress.set_finished(url)
                            else:
                                transfer_error = True
                            ep("Exception -> main routine(FileReader):" + str(e))
                        except (socket.error, socket.timeout) as e:
                            transfer_error = True
                            ep("Exception -> main routine(socket):" + str(e))
                            # リトライ対象外エラー発生 ※FTPサーバとの通信異常
                            self.no_retry_err = True
                        except Exception as e:
                            ep("Exception -> main routine:" + str(e))
                            #ファイルなしエラー発生
                            if str(e) in ERR_CATEGORY_NO_FILE_BY_EXCEPT_MSGS:
                                # 対象ファイルがPMの場合 ※SCJ-40067対応
                                if progress.is_pm(url):
                                    lp("no pm file")
                                    # 転送進捗管理クラスに転送ファイルの転送終了を設定する.
                                    progress.set_finished(url, True)
                                    # PMファイルなしは転送を許容するため、立てた転送失敗関連のフラグを戻す.
                                    self.no_retry_err = False
                                else:
                                    lp("Can't retry transfer of internal processing")
                                    self.no_retry_err = True
                                    error_type = STATUS_ERROR_NOFILE
                            else:
                                transfer_error = True
                        finally:
                            end_url_error = self.end_url()
                            if end_url_error != None and end_url_error != 0 :
                                transfer_error = True
                        try:
                            # ファイルハンドルを取得していた場合.
                            if handle != None:
                                # ファイルをクローズする.
                                handle.close()

                                lp("success close handle")
                        except Exception as e:
                            lp("error close handle")
                            ep("Exception -> release handle:" + str(e))
                            # リトライ対象外エラー発生 ※ファイルアクセスエラー、本線転送モード解除状態
                            self.no_retry_err = True

                        # エラーが発生したか、リトライ対象外エラー発生の場合.
                        if transfer_error or self.no_retry_err:
                            # アクセスログ保存（FTP転送失敗）
                            self.send_access_log_ftp_transfer(STATUS_ERROR, url)
                            # FTP転送に失敗した場合、前回ステータスを失敗に更新する
                            self.set_before_transfer_status_error()
                            # ファイル処理ループを抜ける.
                            break
                        # 中止要求を受信していた場合.
                        elif self.stopreq:
                            # CPSWPRO25-4217対応
                            # FTPサーバへファイルが送りきれているなら、転送成功のアクセスログを保存する
                            if progress.is_finished(url):
                                lp("file transfer aborted but transfer completed.")
                                # アクセスログ保存（FTP転送成功）
                                self.send_access_log_ftp_transfer(STATUS_COMPLETE, url)
                                # FTP転送に成功した場合、前回ステータスを成功に更新する
                                self.set_before_transfer_status_success()
                            else:
                                # アクセスログ保存（FTP転送失敗）
                                self.send_access_log_ftp_transfer(STATUS_ERROR, url)
                                # FTP転送に失敗した場合、前回ステータスを失敗に更新する
                                self.set_before_transfer_status_error()
                            # ファイル処理ループを抜ける.
                            break
                        else:
                            # アクセスログ保存（FTP転送成功）
                            self.send_access_log_ftp_transfer(STATUS_COMPLETE, url)
                            # FTP転送に成功した場合、前回ステータスを成功に更新する
                            self.set_before_transfer_status_success()

                        # ファイル処理ループの先頭に戻る.

                    # データベース上の転送ファイル毎の転送済サイズを更新する.
                    self.update_transferred_bytes(transferred_bytes_list)

                    # ファイル転送高速化対応機種の場合(LYNX,COUGAR,OCELOT)
                    if is_support_high_rate_model:
                        # 進捗情報ファイルから転送対象の情報を削除
                        self.remove_progress_info()
                        self.remove_transferred_total_bytes()
                        self.reset_total_bytes_info()

                    # 全転送ファイルの転送でエラーがない、エラーカウンタが5以上、中止要求があった、リトライ対象外エラー発生の場合はジョブ処理ループを抜ける.
                    if not transfer_error or error_count >= self.ERR_THRESHOLD or self.stopreq or self.no_retry_err:
                        break

                    # エラーが発生した場合はエラーカウンタを加算し、転送ルーチンをリトライする.
                    if transfer_error:
                        error_count = error_count + 1
                        lp("error count: " + str(error_count))

                        # update transferred size if error occurred
                        progress.init_remote_sizes(self.get_transferred_size, transferred_bytes_list)

                    # ジョブ処理ループの先頭に戻る.
            # FTPサーバーとのコントロールコネクション接続時にエラーが発生した場合.
            elif result == STATUS_ERROR_CERTIFICATION:
                ep("certification error")
                transfer_error = True
                error_type = STATUS_ERROR_CERTIFICATION
                # アクセスログ保存（FTP接続失敗＆FTPS証明書検証失敗）
                self.send_access_log_ftp_connect(STATUS_ERROR_CERTIFICATION)
                # FTP接続に失敗した場合、前回ステータスを失敗に更新する
                self.set_before_transfer_status_error()
            else:
                ep("auth failed")
                transfer_error = True
                error_type = STATUS_ERROR_AUTH
                # アクセスログ保存（FTP接続失敗）
                self.send_access_log_ftp_connect(STATUS_ERROR_AUTH)
                # FTP接続に失敗した場合、前回ステータスを失敗に更新する
                self.set_before_transfer_status_error()

        # FTPサーバー接続時にエラーが発生した場合.
        else:
            ep("start_transfer failed")
            transfer_error = True
            # アクセスログ保存（FTP接続失敗）
            self.send_access_log_ftp_connect(STATUS_ERROR)
            # FTP接続に失敗した場合、前回ステータスを失敗に更新する
            self.set_before_transfer_status_error()

        try:
            # 転送終了処理.
            self.end_transfer()

            lp("disconnect FTP Server")
        except ftplib.error_proto as e:
            ep("ftplib.error_proto raised.")
        except Exception as e:
            traceback.print_exc()
            transfer_error = True

        # エラーが発生した場合.
        if transfer_error or self.no_retry_err:
            # データベース上の転送状態にerror_typeを設定する.
            self.update_status(error_type)
        # 中止要求を受信していた場合.
        elif self.stopreq:
            lp("aborted")
        # 全転送ファイルの転送が終了した場合.
        elif progress.is_all_finished():
            # データベース上の転送状態にSTATUS_COMPLETEを設定する.
            self.update_status(STATUS_COMPLETE, False)

            # 転送進捗管理クラスの転送ファイル毎のサーバー側ファイルサイズを取得し、転送ファイル毎の転送済サイズを更新する.
            for i, ul in enumerate(self.urllist):
                transferred_bytes_list[i] = progress.get_remote_size(ul)

            # データベース上の転送ファイル毎の転送済サイズを更新する.
            self.update_transferred_bytes(transferred_bytes_list)
        else:
#            lp("aborted??")
            # aborted???
            pass

        lp("transfer end")

    ## 転送開始仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def start_transfer(self):
        ep("!NEED OVERRIDE!")

    ## 認証処理仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return True.
    def auth(self):
        ep("!NEED OVERRIDE!")
        return True

    ## ファイル転送開始仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param pos 転送開始位置.
    #  @return なし.
    def start_url(self, url, pos):
        ep("!NEED OVERRIDE!")

    ## サーバー側ファイルサイズ取得仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return 0.
    def get_transferred_size(self, url):
        ep("!NEED OVERRIDE!")
        return 0

    ## データ転送仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param chunk 転送ブロック格納先ポインタ.
    #  @return True.
    def process_chunk(self, chunk):
        ep("!NEED OVERRIDE!")
        return True

    ## ファイル転送終了仮想処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return なし.
    def end_url(self, url):
        ep("!NEED OVERRIDE!")

    ## 転送終了処理仮想処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def end_transfer(self):
        ep("!NEED OVERRIDE!")

    ## 中止要求処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def stop(self):
        self.stopreq = True
        pass

    ## FTP接続・転送が連続で失敗しているかの判定処理.
    #  @param self オブジェクトポインタ.
    #  @param current_status 今回のステータス.
    #  @return 連続で失敗しているか.(True:連続で失敗している / False:連続で失敗していない)
    def is_retry_fail(self, current_status: bool):
        ret = False
        if current_status != STATUS_COMPLETE and self.before_transfer_status != STATUS_COMPLETE:
            # 今回、前回のステータスがともに成功でないなら、Trueを返す
            ret = True
        return ret

    ## FTP接続アクセスログ送信処理.
    #  @param self オブジェクトポインタ.
    #  @param connect_status 接続ステータス.
    #  @return なし.
    def send_access_log_ftp_connect(self, connect_status: int):
        if self.is_retry_fail(connect_status):
            # アクセスログ保存を行わない
            lp("skip save FTP connect access log")
        else:
            # アクセスログIDの設定
            logid_host = 0
            logid_port = 0
            logid_time = 0
            if self.upload_setting.get("ftp_ftpes_mode") in [None, "0"]:
                if connect_status == STATUS_COMPLETE:
                    # FTP接続成功
                    logid_host = ACCLID_308_FTP_SUCCESS_HOSTNAME
                    logid_port = ACCLID_309_FTP_SUCCESS_PORT
                    logid_time = ACCLID_310_FTP_SUCCESS_TIME
                else:
                    # FTP接続失敗
                    logid_host = ACCLID_311_FTP_FAILURE_HOSTNAME
                    logid_port = ACCLID_312_FTP_FAILURE_PORT
                    logid_time = ACCLID_313_FTP_FAILURE_TIME
            else:
                if connect_status == STATUS_COMPLETE:
                    # FTPS接続成功
                    logid_host = ACCLID_318_FTPS_SUCCESS_HOSTNAME
                    logid_port = ACCLID_319_FTPS_SUCCESS_PORT
                    logid_time = ACCLID_320_FTPS_SUCCESS_TIME
                else:
                    # FTPS接続失敗
                    logid_host = ACCLID_321_FTPS_FAILURE_HOSTNAME
                    logid_port = ACCLID_322_FTPS_FAILURE_PORT
                    logid_time = ACCLID_323_FTPS_FAILURE_TIME

            # ホスト名（先頭８文字）
            dat_host = self.upload_setting["ftp_host_name"].encode("utf-8")[:8]
            # ポート番号
            dat_port = int(self.upload_setting["ftp_port"]).to_bytes(8, byteorder='little')

            # アクセスログ情報送信
            self.send_access_log_ftp(logid_host, dat_host)
            self.send_access_log_ftp(logid_port, dat_port, logid_time)
            if (connect_status == STATUS_ERROR_CERTIFICATION):
                # 証明書による接続失敗の場合、FTPS証明書検証エラーのアクセスログ情報を送信する
                self.send_access_log_ftp(ACCLID_306_FTPS_CERT_VERIFY_ERROR, None,
                                         ACCLID_307_FTPS_CERT_VERIFY_ERROR_TIME)

    ## FTP転送アクセスログ送信処理.
    #  @param self オブジェクトポインタ.
    #  @param transfer_status 転送ステータス.
    #  @param url 転送ファイルのURL.
    #  @return なし.
    def send_access_log_ftp_transfer(self, transfer_status: int, url: str):
        if self.is_retry_fail(transfer_status):
            # アクセスログ保存を行わない
            lp("skip save FTP transfer access log")
        else:
            # アクセスログIDの設定
            logid_transfer = 0
            logid_time = 0
            if self.upload_setting.get("ftp_ftpes_mode") in [None, "0"]:
                if transfer_status == STATUS_COMPLETE:
                    # FTP転送成功
                    logid_transfer = ACCLID_314_FTP_TRANSFER_SUCCESS
                    logid_time = ACCLID_315_FTP_TRANSFER_SUCCESS_TIME
                else:
                    # FTP転送失敗
                    logid_transfer = ACCLID_316_FTP_TRANSFER_FAILURE
                    logid_time = ACCLID_317_FTP_TRANSFER_FAILURE_TIME
            else:
                if transfer_status == STATUS_COMPLETE:
                    # FTPS転送成功
                    logid_transfer = ACCLID_324_FTPS_TRANSFER_SUCCESS
                    logid_time = ACCLID_325_FTPS_TRANSFER_SUCCESS_TIME
                else:
                    # FTPS転送失敗
                    logid_transfer = ACCLID_326_FTPS_TRANSFER_FAILURE
                    logid_time = ACCLID_327_FTPS_TRANSFER_FAILURE_TIME

            # URLからファイル名（先頭８文字）
            dat_filename = url2filename(url).encode("utf-8")[:8]

            # アクセスログ情報送信
            self.send_access_log_ftp(ACCLID_328_FTP_TRANSFER_CONTENTS, dat_filename)
            self.send_access_log_ftp(logid_transfer, None, logid_time)

## 転送処理(FTP)クラス.
class transfer_worker_ftp(transfer_worker_base_resume):
    ## 接続処理のタイムアウト時間(秒).
    connect_timeout = 20

    ## 転送処理のタイムアウト時間(秒).
    transfer_timeout = 30

    ## デフォルト転送先設定取得処理.
    #  @return デフォルト転送先設定.
    @staticmethod
    def get_default_transfer_setting():
        return {"ftp_upload_dir": datetime.datetime.now().strftime("%Y_%m_%d")}

    ## FTPサーバー接続処理.
    #  @param self オブジェクトポインタ.
    #  @return True:正常終了 / False:異常終了.
    def start_transfer(self):
        try:
            # データベースからホスト名を取得する.
            host = self.upload_setting["ftp_host_name"]

            # データベースからポート番号を取得する.
            port = int(self.upload_setting["ftp_port"]) if \
                    "ftp_port" in self.upload_setting else 21

            # Explicitモードが無効の場合.
            if self.upload_setting.get("ftp_ftpes_mode") in [None, "0"]:
                # FTPプロトコルを使用する.
                self.ftp = ftplib.FTP(
                    timeout=transfer_worker_ftp.connect_timeout
                )
            else:
                # FTPSプロトコルを使用する.
                self.ftp = FTP_TLS_EX(
                    timeout=transfer_worker_ftp.connect_timeout,
                    setting_id=self.upload_setting.get("setting_id"),
                    extra_cert_str=self.upload_setting.get("ftp_cert"),
                    ftp_check_cert=True if self.upload_setting.get("ftp_check_cert") == "1" else False
                )

                # always check the certs
                self.ftp.set_cert_reqs(ssl.CERT_REQUIRED)

            # 指定されたホストのポートに接続する.
            self.ftp.connect(host, port)
        except Exception as e:
            ep(e)
            return False

        return True

    ## FTPサーバーコントロールコネクション接続処理.
    #  @param self オブジェクトポインタ.
    #  @return True:正常終了 / False:異常終了.
    def auth(self):
        try:
            # FTPサーバーにログインする.
            self.ftp.login(
                self.upload_setting["ftp_user_name"].encode("utf-8").decode("latin-1"),
                self.upload_setting["ftp_password"].encode("utf-8").decode("latin-1")
            )

            # Explicitモードが有効の場合.
            if self.upload_setting.get("ftp_ftpes_mode") not in [None, "0"]:
                # セキュアデータ接続をセットアップする.
                self.ftp.prot_p()
        except ssl.SSLError as e:
            traceback.print_exc()
            ep(e)
            return STATUS_ERROR_CERTIFICATION
        except Exception as e:
            # ログインできない場合はエラーを返す.
            traceback.print_exc()
            ep(e)
            return STATUS_ERROR_AUTH

        # パッシブモードの有効/無効設定を行う.
        if self.upload_setting.get("ftp_pasv_mode") in [None, "0"]:
            self.ftp.set_pasv(False)
        else:
            self.ftp.set_pasv(True)

        # サーバ側ディレクトリ名を取得する.
        updir = self.transfer_setting.get("ftp_upload_dir")

        # サーバ側ディレクトリ名の指定がないか空白の場合.
        if updir is None or updir == "":
            # サーバ側ディレクトリにサーバ側デフォルトディレクトリ名を設定する.
            updir = transfer_worker_ftp.get_default_transfer_setting().get("ftp_upload_dir")

        # FTPサーバ上にDistination Directoryのディレクトリを作成
        self.make_server_dir(updir)
        # アップロード設定情報に"upload_dir"キーが存在するPM転送の場合
        if "pm_upload_dir" in self.upload_setting and self.upload_setting["pm_upload_dir"] is not None:
            # FTPサーバ上にPM Titleのディレクトリを作成
            self.make_server_dir(self.upload_setting["pm_upload_dir"])

        return NO_ERROR

    ## ファイル転送開始処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param urllist 転送元ファイルURLリスト.
    #  @param transferred_bytes_list 転送済サイズリスト.
    #  @param remote_sizes サーバー側のファイルサイズ.
    #  @param url_index 転送元ファイルインデックス.
    #  @return URL_OK_RESUME:正常終了(Resumeあり) / URL_OK_UNRESUME:正常終了(Resumeなし) / \n
    #          URL_ERROR:エラー終了 / URL_ERROR_SVR_UNRESUME:450, 550エラーのため再開不可.
    def start_url(self, url, urllist, transferred_bytes_list, remote_sizes, url_index):
        ret = self.URL_ERROR

        # ファイル名を取得する.
        filename = url2filename(url)

        lp("start transfer: " + filename)

        try:
            self.ftp.voidcmd("TYPE I")

            transferred_byte = transferred_bytes_list[url_index]

            lp("check transfer type -> transferred_byte:" + str(transferred_byte) + " / remote_sizes:" + str(remote_sizes))

            #STOR : not(transferred_byte > 0 and transferred_byte <= remote_sizes)
            #       -> (not transferred_byte > 0) or (not transferred_byte <= remote_sizes)
            #       -> transferred_byte <= 0 or transferred_byte > remote_sizes
            #              [transferred_byte] : won't be negative number
            #       -> transferred_byte == 0 or transferred_byte > remote_sizes
            # 転送済サイズが0またはサーバー側のファイルサイズより大きい場合.
            if (transferred_byte == 0 or transferred_byte > remote_sizes
                and is_resumable_url(url) and getattr(self, "is_resumable_server", True)):
                # STOR(新規作成・上書き)コマンドを送信し、転送を初期化する.
                self.conn = self.ftp.transfercmd(("STOR " + filename).encode("utf-8").decode("latin-1"))
                ret = self.URL_OK_UNRESUME
                lp("Transfer by STOR")
            # 転送済サイズが1以上で且つ転送ファイルのサイズより小さい場合.
            else:
                # APPE(追記)を送信し、転送を初期化する.
                self.conn = self.ftp.transfercmd(("APPE " + filename).encode("utf-8").decode("latin-1"))
                ret = self.URL_OK_RESUME
                lp("Transfer by APPE")
            # ソケットのブロッキング処理のタイムアウト値を指定する.
            self.conn.settimeout(transfer_worker_ftp.transfer_timeout)
        except (ftplib.error_temp, ftplib.error_perm) as e:
            ep(str(e))

            # 450, 550エラーが通知された場合は再開不可エラーとする.
            if (str(e).startswith("450") or str(e).startswith("550")):
                ep("server cannot accept APPE")

                ret = self.URL_ERROR_SVR_UNRESUME
                self.is_resumable_server = False
                # 再開不可エラーは、ファイルの先頭から送り直しのため転送済サイズを0にする。
                transferred_bytes_list[url_index] = 0
            else:
                pass
        except (socket.error, socket.timeout) as e:
            ep(e)
            raise e
        except Exception as e:
            ep(e)

        return ret

    ## サーバー側のファイルサイズ取得処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @return サーバー側のファイルサイズ(ファイルがなければ0を返す).
    def get_transferred_size(self, url):
        size = 0
        if is_resumable_url(url):
            # ファイル名を取得する.
            filename = url2filename(url)

            try:
                # サーバー側のファイルサイズを取得する.
                size = self.ftp.size(filename.encode("utf-8").decode("latin-1"))

                lp(url + " size = " + str(size))
            except (socket.error, socket.timeout) as e:
                ep(e)
                # リトライ対象外エラー発生
                self.no_retry_err = True
            except Exception as e:
                ep(e)

        return size

    ## データ送信処理.
    #  @param self オブジェクトポインタ.
    #  @param chunk 送信するデータの格納先ポインタ.
    #  @return True:正常終了 / False:異常終了.
    def process_chunk(self, chunk):
        # データコネクション接続済のソケットがある場合.
        if "conn" in dir(self):
            try:
                # ソケットにデータを送信する.
                if isinstance(chunk, str):
                    self.conn.sendall(chunk.encode())
                elif isinstance(chunk, bytes):
                    self.conn.sendall(chunk)
                else:
                    raise Exception("chunk type unknow")

                return True
            except (socket.error, socket.timeout) as e:
                ep("sendall failed errorcode=" + str(e))
                raise e

        return False

    ## ファイル転送終了処理.
    #  @param self オブジェクトポインタ.
    #  @return 正常時は0、exceptionが発生した場合は-1.
    def end_url(self):
        # データコネクション接続済のソケットがある場合.
        if "conn" in dir(self):
            end_url_error = 0
            if isinstance(self.conn, ssl.SSLSocket):
                try:
                    self.conn = self.conn.unwrap()
                    lp("Executed SSL shutdown handshake for data connection")
                except Exception as e:
                    ep(e)
                    end_url_error = -1

            try:
                self.conn.shutdown(socket.SHUT_RDWR)
                lp("Executed shutdown for data connection")
            except Exception as e:
                ep(e)
                end_url_error = -1

            try:
                self.conn.close()
                lp("Executed close for data connection")
            except Exception as e:
                ep(e)
                end_url_error = -1

            try:
                lp(self.ftp.getresp())
            except Exception as e:
                lp("Failed to get response from server")
                ep(e)
                end_url_error = -1

            del self.conn
            return end_url_error

    ## 転送終了処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def end_transfer(self):
        # 接続中のFTPサーバーがある場合.
        if "ftp" in dir(self):
            try:
                # FTPサーバに QUIT コマンドを送信し、接続を閉じる.
                self.ftp.quit()
            except Exception as e:
                ep(e)

            try:
                # 接続を一方的に閉じる.
                # ※既に閉じた接続に対して実行すべきではありません（例えば quit() を呼び出して成功した後など）
                self.ftp.close()
            except Exception as e:
                ep(e)

            try:
                # ftpオブジェクトを削除する.
                del self.ftp
            except Exception as e:
                ep(e)

    ## FTPサーバ上ディレクトリ作成処理.
    #  @param self オブジェクトポインタ.
    #  @param dir 作成するディレクトリパス.
    #  @return なし.
    def make_server_dir(self, dir):
        # サーバ側ディレクトリ名がUnicodeの場合.
        if isinstance(dir, str):
            # Unicodeの文字列をUTF-8の文字コードのASCII文字列に変換する.
            dir = dir
        try:
            # "/"文字でディレクトリを分割
            for u in dir.split('/'):
                #　先頭、末尾、"//"といった場合は、何もしないで次へスキップ
                if u != "":
                    try :
                        # 今いる場所をカレントディレクトリに設定(ディレクトリを１つずつ降りていく)
                        self.ftp.cwd(u.encode("utf-8").decode("latin-1"))
                        lp("cwd " + u)
                    # ディレクトリが無い場合は、450,550エラーが返ってくる
                    except (ftplib.error_temp, ftplib.error_perm) as e:
                        # エラーコード取得 "550 Failed to change directory."
                        if str(e)[:3] in ["450","550"]:
                            # 今いる場所にディレクトリ作成
                            self.ftp.mkd(u.encode("utf-8").decode("latin-1"))
                            lp("mkd " + u)
                            # 今いる場所をカレントディレクトリに設定
                            self.ftp.cwd(u.encode("utf-8").decode("latin-1"))
                            lp("cwd " + u)
                        else:
                            # 450/550 以外のエラーは想定外エラーであるため、ディレクトリ作成失敗
                            raise e
        except Exception as e:
            ep("failed make dir:"+ dir)
            ep("exept:" + str(e))
