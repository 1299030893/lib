import os
import json
import pycurl
import urllib.request, urllib.parse, urllib.error
from time import time
import math
import socket
from base import *
import ssl
import subprocess
import filecmp
import io
import re
from pyasn1_modules import rfc2459, pem
from pyasn1.codec.der import decoder
import pyasn1.type.univ as univ
from io import StringIO
from urllib.parse import urlparse
from wa import lp, ep, db_factory
from wa.plugin.CurlJobResultHandler import JobResultHandler, ChunkWrapper, CurlResultHandler
from wa.plugin.base_with_resume import TransferWorkerBaseResume, _url2filename
from wa.plugin.base import transfer_setting_editor_base, STATUS_ERROR, STATUS_ERROR_AUTH, STATUS_ERROR_CAPACITY, STATUS_ERROR_CERTIFICATION

# デフォルトの証明書ファイル.
CERT_BASE_FILE = "/opt/wa/bin/wa/plugin/cacert.pem"

# cURL接続用証明書ファイル(デフォルトの証明書ファイルのデータに追加された証明書データを追記して作成する).
CERT_TEMP_FILE = "/tmp/wa/cacert.pem"

# the length of issuer files match the last intermediate certificate 
MATCH_ISSUER_FILE_LEN = 0

# SonyCi default port
PORT_HTTPS = 443

## システムID取得処理.
#  @return システムID.
def _get_system_id_from_database():

    # データベースを取得する.
    dbase = db_factory()

    try:
        value = 'Unknown'
        sql = "SELECT value FROM properties WHERE key IN ('System.ModelName', 'System.SerialNumber')\
 ORDER BY key limit 2;"

        # sqlに記述したSQLコマンドを実行する.
        data = dbase.execute(sql).fetchall()

        value = data[0][0] + "_" + data[1][0]
    except Exception as ex:
        ep(ex)

    # データベースをクローズする.
    dbase.close()

    # システムIDを返す.
    return value

## cURLオプション設定処理.
#  @param curl cURL.
#  @return なし.
def _set_curl_options(curl):
    SUPPORT_CIPHERS = "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-ECDSA-AES256-SHA384:ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-SHA384:DHE-RSA-AES256-GCM-SHA384:DHE-RSA-AES256-SHA256:DHE-RSA-AES256-CCM:DHE-DSS-AES256-GCM-SHA384:DHE-DSS-AES256-SHA256:ECDHE-ECDSA-AES128-CCM:ECDHE-ECDSA-AES128-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-SHA256:DHE-RSA-AES128-SHA256:DHE-RSA-AES128-CCM:DHE-DSS-AES128-GCM-SHA256:DHE-DSS-AES128-SHA256:ECDHE-ECDSA-AES256-SHA:ECDHE-RSA-AES256-SHA:DHE-RSA-AES256-SHA:DHE-DSS-AES256-SHA:ECDHE-ECDSA-AES128-SHA:ECDHE-RSA-AES128-SHA:DHE-RSA-AES128-SHA:DHE-DSS-AES128-SHA:AES256-GCM-SHA384:AES256-SHA256:AES128-SHA256:AES128-SHA"
    curl.setopt(pycurl.TIMEOUT, transfer_worker_gateway.OPERATION_TIMEOUT)
    # Set up HTTPS certificate check.
    curl.setopt(pycurl.SSL_VERIFYPEER, 1) # check certificate is proper[0/1]
    curl.setopt(pycurl.SSL_VERIFYHOST, 2) # check certificate URL match[off = 0, on = 2]
    curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1 | pycurl.SSLVERSION_MAX_TLSv1_2)
    curl.setopt(pycurl.SSL_CIPHER_LIST, SUPPORT_CIPHERS)
    cert_bundle = CERT_TEMP_FILE
    curl.setopt(pycurl.CAINFO, cert_bundle)
    curl.setopt(pycurl.COOKIEFILE, '')    # Makes curl cookie aware, understanding, parsing, keeping.
    #curl.setopt(pycurl.VERBOSE, True)
    # SCJ-40238→40262対応(TIMEOUT時にcUrlから発生するシグナルでスレッドが終了してしまうのでシグナル不使用オプションを設定する).
    curl.setopt(pycurl.NOSIGNAL, 1)


## 接続用証明書ファイル作成処理.
#  @param なし.
#  @return なし.
def _make_ca_file():
    # 接続用の証明書ファイルが作成されていない場合.
    if not os.path.exists(CERT_TEMP_FILE):
        # 既存の証明書ファイルから接続用の証明書ファイルを作成する.
        with open(CERT_BASE_FILE, "r") as fhr, open(CERT_TEMP_FILE, "w") as fhw:
            fhw.write(fhr.read())
            fhw.write("\n")

        cert_str = None

        # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
        with db_factory() as dbase:
            # データベースから本登録されたSony Ci用証明書データを読み出す.
            sql = "select certificate from certificates where setting_id = 1 and temporary = 0;"
            data = dbase.execute(sql).fetchall()

            lp("##### _make_ca_file len:" + str(len(data)))
            if isinstance(data, list) and len(data) > 0:
                cert_str = data[0][0]

        # DBから証明書データが読み出せた場合.
        if cert_str is not None:
            # DBから読み出した証明書データを接続用の証明書ファイルに追記する.
            with open(CERT_TEMP_FILE, "a") as fhw:
                fhw.write(data[0][0])

## 接続用証明書ファイル削除処理.
#  @param なし.
#  @return なし.
def _delete_ca_file():
    # 接続用の証明書ファイルが存在する場合.
    if os.path.exists(CERT_TEMP_FILE):
        os.unlink(CERT_TEMP_FILE)

## delete tmp file for ocsp check
#  @param depth   the depth of server cert
#  @return None.
def _delete_all_ocsp_tmp_file(depth):
    for index in range(depth):
        tmp_file = "/tmp/wa/Ci_server_" + str(index) + ".pem"
        if os.path.exists(tmp_file):
            os.unlink(tmp_file)
    for index in range(MATCH_ISSUER_FILE_LEN):
        tmp_file = "/tmp/wa/Ci_server_rootca_" + str(index) + ".pem"
        if os.path.exists(tmp_file):
            os.unlink(tmp_file)

## create tmp file for each depth cert of server cert chain
#  @param chain    server chain
#  @return None.
def _make_tmp_cert_file(chain):
    depth = 0
    for cert in chain:
        tmp_cert = "/tmp/wa/Ci_server_" + str(depth) + ".pem"
        with open(tmp_cert, "w") as fhw:
            fhw.write(cert)
        depth += 1

## get cert chain of server
#  @param host    server host
#  @param port    server port
#  @return chain  server chain
def get_cert_chain(host, port):
    chain = []
    connect = host + ":" + str(port)
    p = subprocess.Popen(["openssl", "s_client", "-showcerts", "-connect", connect],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    output, err = p.communicate()
    offset = len("-----END CERTIFICATE-----")
    data = output.decode()
    while True:
        cert_start = data.find("-----BEGIN CERTIFICATE-----")
        cert_end = data.find("-----END CERTIFICATE-----")
        if cert_start == -1 or cert_end == -1:
            break
        cert = data[cert_start : cert_end + offset]
        chain.append(cert)
        data = data[cert_end + offset :]

    return chain

## get ocsp uri list in the cert
#  @param   depth       the index of Server depth
#  @return  urilist     ocsp uri list of the cert
def get_ocsp_urls(depth):
    server_cert_file = "/tmp/wa/Ci_server_" + str(depth) + ".pem"
    uri_list = []
    cmdline = ["openssl", "x509", "-noout", "-ocsp_uri", "-in", server_cert_file]
    p = subprocess.Popen(cmdline, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = p.communicate()
    uris = stdout.decode()
    if uris == '':
        return uri_list

    #remove '\n' from prefix and suffix, and split urls by '\n'
    uri_list = uris.strip('\n').split('\n')

    return uri_list

## send ocsp request and get the result
#  @param   cert_file        the cert that need to query status
#  @param   issuer_file      issuer file of the cert_file
#  @param   url              url of ocsp responder
#  @return  retval           ocsp result
def ocsp_request(cert_file, issuer_file, url):
    ca_cert = CERT_TEMP_FILE
    parsed_result=urlparse(url)
    if parsed_result.hostname == '' or parsed_result.hostname is None:
        raise ssl.SSLError("ocsp hostname parse failed")
    header = "Host=" + parsed_result.hostname
    timeout = '300'
    validity_period = '300'
    cmdline = ["openssl", "ocsp", "-issuer", issuer_file, "-verify_other", issuer_file, "-cert", cert_file, "-CAfile", ca_cert, "-url", url,
            "-header", header, "-timeout", timeout, "-validity_period", validity_period, "-no_nonce"]
    ph = subprocess.Popen(cmdline, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout_data, stderr_data = ph.communicate()
    lp(stdout_data.decode())
    ep(stderr_data.decode())
    # OCSP ............
    stdout_data = stdout_data + stderr_data
    stdout_data = stdout_data.decode().casefold()
    retval = 'unknown'
    if stdout_data.find("error") != -1 :
        lp("OCSP VERIFY : error")
        retval = 'error'
    elif stdout_data.find("revoked") != -1 :
        lp("OCSP VERIFY : revoked")
        retval = 'revoked'
    elif stdout_data.find("good") != -1 :
        lp("OCSP VERIFY : good")
        retval = 'good'
    else :
        lp("OCSP VERIFY : UNKNOWN")
        retval = 'unknown'

    return retval

## send ocsp request and get the result
#  @param   cert_file        the cert that need to query status
#  @param   issuer_file      issuer file of the cert_file
#  @param   ocsp_urls        url list of ocsp responder
#  @return  retval           ocsp result
def ocsp_result(ocsp_urls, cert_file, issuer_files):
    for issuer_file in issuer_files:
        good_cnt = 0
        for url in ocsp_urls:
            result = ocsp_request(cert_file, issuer_file, url)
            if result == 'revoked':
                raise ssl.SSLError("OCSP Verify Failed")
            elif result == 'good':
                good_cnt += 1
        if good_cnt > 0:
            # check with current issue file successful
            return True
        else:
            # check with next issue file
            continue
    return False

## parse the certificate to get the issuer name and subject name
#  @param   cert_str    the content of certificate
#  @return  issuer_name subject_name
def parse_cert(cert_str):
    issuer_name = ''
    subject_name = ''
    strio = io.StringIO()
    strio.write(cert_str)
    strio.seek(0)
    cert_data = pem.readPemFromFile(strio)
    strio.close()
    cert, _ = decoder.decode(cert_data, asn1Spec=rfc2459.Certificate())
    try:
        issuers = cert["tbsCertificate"]["issuer"].getComponent()
        for i in issuers:
            for r in i:
                tp = r.getComponentByName('type')
                if tp == rfc2459.id_at_commonName:
                    i_cn, _ = decoder.decode(r.getComponentByName('value'), asn1Spec=rfc2459.X520CommonName())
                    issuer_name = i_cn.getComponent()
                    break
            if issuer_name != '':
                break
        subject = cert["tbsCertificate"]["subject"].getComponent()
        for s in subject:
            for r in s:
                tp = r.getComponentByName('type')
                if tp == rfc2459.id_at_commonName:
                    s_cn, _ = decoder.decode(r.getComponentByName('value'), asn1Spec=rfc2459.X520CommonName())
                    subject_name = s_cn.getComponent()
                    break
            if subject_name != '':
                break
    except Exception as ex:
        ep(ex)
    return issuer_name, subject_name

## check if the issuer name is in root certificates or not
#  @param   file    CERT_TEMP_FILE
#  @param   issuer  issuer name to be checked
#  @return  issuer_file null or the actuall issue file list
def check_issuer_in(file, issuer):
    lp("check_issuer_in start")
    issuer_files = []
    index = 0
    with open(file, "r") as fhr:
        CAs = fhr.read()
    for m in re.finditer(r'-----BEGIN CERTIFICATE-----((?:.|\n)*?)-----END CERTIFICATE-----', CAs):
        s = StringIO()
        s.write(CAs[m.start() : m.end()])
        s.seek(0)

        cert_data = pem.readPemFromFile(s)
        s.close()
        cert, _ = decoder.decode(cert_data, asn1Spec=rfc2459.Certificate())
        subject = cert["tbsCertificate"]["subject"].getComponent()
        for sbj in subject:
            issuer_file = ''
            for r in sbj:
                tp = r.getComponentByName('type')
                if tp == rfc2459.id_at_commonName:
                    s_cn, _ = decoder.decode(r.getComponentByName('value'), asn1Spec=rfc2459.X520CommonName())
                    subject_name = s_cn.getComponent()
                    if subject_name == issuer:
                        issuer_file = "/tmp/wa/Ci_server_rootca_" + str(index) + ".pem"
                        index += 1
                        with open(issuer_file, "w") as fhw:
                            fhw.write(CAs[m.start() : m.end()])
                        issuer_files.append(issuer_file)
                        break
            if issuer_file != '':
                break
    lp("check_issuer_in end")
    return issuer_files

## check ocsp status
#  @param   depth_len     cert chain len
#  @return  result of the ocsp check True if verify success, raise error if any error occurred
def check_ocsp(depth_len):
    last_cert = "/tmp/wa/Ci_server_" + str(depth_len - 1) + ".pem"
    with open(last_cert, "r") as fhr:
        cert_str = fhr.read()
        issuer, subject = parse_cert(cert_str)
        if issuer == subject:
            #server sent root CA, ignore it because it maybe not trusted
            check_len = depth_len - 1
            if check_len == 0:
                raise ssl.SSLError("Server only send root CA")
        else:
            #server did not send root CA
            check_len = depth_len

        for depth in range(check_len):
            cert_file = "/tmp/wa/Ci_server_" + str(depth) + ".pem"
            if depth + 1 < check_len:
                #not the last cert
                issuer_files= ["/tmp/wa/Ci_server_" + str(depth + 1) + ".pem"]
            else:
                #the last cert
                with open(cert_file, "r") as cfr:
                    cert_str = cfr.read()
                    issuer, subject = parse_cert(cert_str)
                    issuer_files = check_issuer_in(CERT_TEMP_FILE, issuer)
                    global MATCH_ISSUER_FILE_LEN
                    MATCH_ISSUER_FILE_LEN = len(issuer_files)
                    if MATCH_ISSUER_FILE_LEN == 0:
                        raise ssl.SSLError("Not found Trusted Root Certification")
            ocsp_urls = get_ocsp_urls(depth)
            if len(ocsp_urls) == 0:
                raise ssl.SSLError("No OCSP URL found in the cert.")
            result = ocsp_result(ocsp_urls, cert_file, issuer_files)
            if not result:
                raise ssl.SSLError("OCSP Verify Failed")
    return True

## 転送先設定編集処理クラス.
class transfer_setting_editor_gateway(transfer_setting_editor_base):
    END_POINT_AUTHENTICATE  = "/oauth2/authenticate"
    END_POINT_REFRESH_TOKEN = "/oauth2/refresh"

    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __init__(self):
        super(transfer_setting_editor_gateway, self).__init__()

        # 'Job' protocol
        self.curl             = None
        self.job_id           = None
        self.transfer_setting = None
        self.failure_reason   = STATUS_ERROR # Only valid if not passed

    ## BASIC認証処理.
    #  @param self オブジェクトポインタ.
    #  @param setting_id 設定ID.
    #  @param username ユーザ名.
    #  @param password パスワード.
    #  @return True:正常終了 / False:異常終了.
    def on_auth_request(self, setting_id, username, password):
        try:
            result = False

            # 接続用の証明書ファイルを作成する.
            _make_ca_file()

            # cURLを取得する.
            curl = pycurl.Curl()

            # 転送設定を取得する.
            settings = self.get_upload_setting(setting_id)

            result = self.check_and_refresh_authorisation(curl, setting_id,
                        settings, _get_system_id_from_database(), username, password)

            # 接続用の証明書ファイルを削除する.
            _delete_ca_file()

        except Exception as ex:
            ep(ex)
        finally:
            # データベースをクローズする.
            curl.close()

        return result

    ## ジョブ情報設定処理.
    #  @param self オブジェクトポインタ.
    #  @param job_id ジョブID.
    #  @param transfer_setting 転送先設定.
    #  @return なし.
    def set_for_job(self, job_id, transfer_setting):
        self.job_id = job_id
        self.transfer_setting = transfer_setting

    ## 認証データの検査更新処理.
    #  @param self オブジェクトポインタ.
    #  @param curl cURL.
    #  @param setting_id 設定ID.
    #  @param settings 設定.
    #  @param system_id システムID.
    #  @param username ユーザ名.
    #  @param password パスワード.
    #  @return True:正常終了 / False:異常終了.
    def check_and_refresh_authorisation(self, curl, setting_id, settings, system_id, username = None, password = None):
        self.curl = curl
        ocsp_passed = False
        lp("checking for Ingest Gateway credentials, swapping for token if necessary")
        refresh_token = settings.get(transfer_worker_gateway.STGNAME_REFRESH_TOKEN, "")
        access_token  = settings.get(transfer_worker_gateway.STGNAME_ACCESS_TOKEN, "")

        with JobResultHandler(self, "authenticating user/token") as result_handler:
            _set_curl_options(curl)

            cloud_service = settings.get(transfer_worker_gateway.STGNAME_URL, "").rstrip(" /\\")
            if not username:
                username = settings.get(transfer_worker_gateway.STGNAME_USER_NAME, "")
            if not password:
                password = settings.get(transfer_worker_gateway.STGNAME_PASSWORD, "")

            # Special case. If already swapped password for token, validate/refresh it.
            if not username and not password and refresh_token:
                url = cloud_service + self.END_POINT_REFRESH_TOKEN
                lp("Refreshing token")
                fields = { transfer_worker_gateway.FIELD_REFRESH_TOKEN : refresh_token,
                        transfer_worker_gateway.FIELD_SYSTEMID : str(system_id) }
            else:
                url = cloud_service + self.END_POINT_AUTHENTICATE
                lp("Authenticating")
                if type(username) == str:
                    username = username
                if type(password) == str:
                    password = password
                fields = { transfer_worker_gateway.FIELD_USERNAME : username,
                        transfer_worker_gateway.FIELD_PASSWORD : password,
                        transfer_worker_gateway.FIELD_SYSTEMID : str(system_id) }
            curl.setopt(pycurl.URL, str(url))
            curl.setopt(pycurl.POSTFIELDS, urllib.parse.urlencode(fields))
            
            lp("ocsp check start")
            chain = []
            e_msg = ''
            try:
                parsed_result=urlparse(url)
                if parsed_result.hostname == '' or parsed_result.hostname is None:
                    raise ssl.SSLError("hostname parse failed")
                if parsed_result.port == '' or parsed_result.port is None:
                    port = PORT_HTTPS
                else:
                    port = parsed_result.port

                chain = get_cert_chain(parsed_result.hostname, port)
                if len(chain) == 0:
                    raise ssl.SSLError("failed to get server's certification chain")
                _make_tmp_cert_file(chain)
                ocsp_passed = check_ocsp(len(chain))
            except ssl.SSLError as es:
                e_msg = es
                ep(e_msg)
                self.failure_reason = STATUS_ERROR_AUTH
                ocsp_passed = False
            except Exception as e:
                e_msg = e
                ep(e_msg)
                self.failure_reason = STATUS_ERROR_AUTH
                ocsp_passed = False

            _delete_all_ocsp_tmp_file(len(chain))
            lp("ocsp check end")
            if ocsp_passed:
                lp("OCSP Verify Successful")
                curl.perform()

        updated = False
        passed = result_handler.passed and ocsp_passed
        if passed:
            json_data = json.loads(result_handler.getvalue())
            new_access_token = json_data.get(transfer_worker_gateway.FIELD_ACCESS_TOKEN, "")
            new_refresh_token = json_data.get(transfer_worker_gateway.FIELD_REFRESH_TOKEN, "")

            # If we're using a token, don't want the original name/password in the database
            clear_username_password = len(new_refresh_token) > 0 and (len(username) > 0 or len(password) > 0)

            # If anything's changed...
            if (clear_username_password or
                    access_token != new_access_token or refresh_token != new_refresh_token):
                settings[transfer_worker_gateway.STGNAME_ACCESS_TOKEN] = new_access_token
                settings[transfer_worker_gateway.STGNAME_REFRESH_TOKEN] = new_refresh_token
                settings[transfer_worker_gateway.STGNAME_PASSWORD] = ""
                settings[transfer_worker_gateway.STGNAME_USER_NAME] = ""
                updated = True

        elif result_handler.response_code == CurlResultHandler.HTTP_UNAUTHORIZED\
                or result_handler.response_code == CurlResultHandler.HTTP_BAD_REQUEST\
                or result_handler.response_code == CurlResultHandler.HTTP_FORBIDDEN:
            ep("Token refresh failed")
            self.failure_reason = STATUS_ERROR_AUTH

        # Write back upload settings, including response if not worked.
        if not ocsp_passed:
            result_handler.response = "NG"
            result_handler.response_message = "failed when authenticating user/token [ %s ]" % (e_msg)
        elif updated or (not passed and self.job_id == None):
            settings[transfer_worker_gateway.STGNAME_VERIFIED] = str(result_handler.response)
            settings[transfer_worker_gateway.STGNAME_VERIFIED_MSG] = str(result_handler.response_message)
            if not self.set_upload_setting(setting_id, settings):
                ep("Couldn't write updated authorization settings to database")

        return passed

## HTTPS転送処理クラス.
class transfer_worker_gateway(TransferWorkerBaseResume):

    STGNAME_ACCESS_TOKEN  = "gateway_access_token"
    STGNAME_REFRESH_TOKEN = "gateway_refresh_token"
    STGNAME_URL           = "gateway_url"
    STGNAME_MULTI_ENABLE  = "gateway_multi_connect"
    STGNAME_USER_NAME     = "gateway_user_name"
    STGNAME_PASSWORD      = "gateway_password"
    STGNAME_VERIFIED      = "verified"
    STGNAME_VERIFIED_MSG  = "verified_message"

    END_POINT_PREPARE     = "/upload/prepare"
    END_POINT_UPLOAD_CHUNK = "/upload/chunk"
    END_POINT_UPLOAD_COMPLETE = "/upload/complete"

    FIELD_USERNAME        = "username"
    FIELD_PASSWORD        = "password"
    FIELD_SYSTEMID        = "system_id"
    FIELD_ACCESS_TOKEN    = "access_token"
    FIELD_REFRESH_TOKEN   = "refresh_token"
    FIELD_FILENAME        = "file_name"
    FIELD_FILESIZE        = "file_size"
    FIELD_FILE_OFFSET     = "file_offset"
    FIELD_TIME_SYNC       = "time_sync"
    FIELD_SEQ_NO          = "seq_no"

    # SCJ-40238対応(回避策としてタイムアウト値を90秒から220秒に変更する).
    OPERATION_TIMEOUT     = 220

    OUTPUT_SPEED_RESULT   = True
    OUTPUT_SPEED_TO_FILE  = False

    # Adaptive chunk sizing (default is on).
    USE_ADAPTIVE_CHUNKSIZE    = True
    IDEAL_CHUNK_TRANSFER_TIME = 10
    DEFAULT_CHUNK_SIZE        = 256 * 1024
    MIN_CHUNK_SIZE            = 64 * 1024

    # Set max chunk size to match Ingest Gateway handling (part buffering limit).
    IG_BUFFER_MB              = 12
    MAX_CHUNK_SIZE            = IG_BUFFER_MB * 1024 * 1024

    # Will run multi connections past a certain chunk size (determined bitrate).
    USE_MULTI_CONNECT         = False
    USE_VARIABLE_MULTI_CONNECT= True
    FIXED_CONNECTIONS         = 5
    MAX_CONNECTIONS           = 15
    # Work out bandwidth each connection runs at to share max chunk size.
    SPEED_PER_CONNECTION_KB   = math.trunc(int((IG_BUFFER_MB * 1024) / (IDEAL_CHUNK_TRANSFER_TIME * MAX_CONNECTIONS)))
    # Calculate number of connections to use based on sharing buffer.
    # Push it slightly: want to use more connections if possible.
    CHUNK_SIZE_PER_CONNECTION = SPEED_PER_CONNECTION_KB * 1024 * IDEAL_CHUNK_TRANSFER_TIME * 0.9
    # Minimum bandwidth before considering using multi connections.
    MIN_MULTI_CONNECTIONS_SIZE= CHUNK_SIZE_PER_CONNECTION


    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param manager 生成元クラス.
    #  @param upload_setting 転送設定.
    #  @param transfer_setting 転送先設定.
    #  @param urllist 転送元ファイルURLリスト.
    #  @return なし.
    def __init__(self, manager, upload_setting, transfer_setting, urllist):
        """ Override adds variables for resuming previous upload state. """
        enable_multi_connection = upload_setting.get(self.STGNAME_MULTI_ENABLE, "True")
        self.USE_MULTI_CONNECT = enable_multi_connection == "True"

        self.multi_connections = self.FIXED_CONNECTIONS

        TransferWorkerBaseResume.__init__(self, manager, upload_setting, transfer_setting, urllist)
        self.cloud_service  = str(upload_setting[self.STGNAME_URL]).rstrip(" /\\")
        self.curl           = None
        self.result_handler = None
        self.curl_share     = None
        self.system_id      = ""
        self.filename       = ""
        self.chunks_sent    = 0
        self.result_buffer  = None

        # Multiconn curl only used if speed big enough
        self.multiconn_curls = []
        self.multi_curl      = None

    ## サーバー接続処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _start_transfer(self):
        # 接続用の証明書ファイルを作成する.
        _make_ca_file()

        self.curl_share = pycurl.CurlShare()
        self.curl_share.setopt(pycurl.SH_SHARE, pycurl.LOCK_DATA_COOKIE)
        self.curl_share.setopt(pycurl.SH_SHARE, pycurl.LOCK_DATA_DNS)
        if hasattr(pycurl, "LOCK_DATA_SSL_SESSION"):
            lp("Sharing SSL Sessions")
            self.curl_share.setopt(pycurl.SH_SHARE, pycurl.LOCK_DATA_SSL_SESSION)
        else:
            ep("Old version of PyCurl... can't share SSL session.")

        self.curl = pycurl.Curl()
        self.curl.setopt(pycurl.SHARE, self.curl_share)

        _set_curl_options(self.curl)
        lp("starting Ingest Gateway transfer")
        self.system_id = _get_system_id_from_database()

    ## BASIC認証処理.
    #  @param self オブジェクトポインタ.
    #  @return True:正常終了 / False:異常終了.
    def _auth(self):
        # Use the editor class to get/update authentication.
        checker = transfer_setting_editor_gateway()
        checker.set_for_job(self.job_id, self.transfer_setting) # Want to write any error result into job table
        result = checker.check_and_refresh_authorisation(self.curl, self.setting_id,
                                                        self.upload_setting, self.system_id)
        if not result:
            self.failure_reason = checker.failure_reason
        return result

    ## BASIC認証情報取得処理.
    #  @param self オブジェクトポインタ.
    #  @param fields BASIC認証情報格納先.
    #  @return なし.
    def _add_auth_fields(self, fields):
        # Add authentication field parts
        token = self.upload_setting[self.STGNAME_ACCESS_TOKEN]
        if len(token):
            fields[self.FIELD_ACCESS_TOKEN] = token
        else:
            username = self.upload_setting[self.STGNAME_USER_NAME]
            password = self.upload_setting[self.STGNAME_PASSWORD]
            if type(username) == str:
                username = username
            if type(password) == str:
                password = password
            fields[self.FIELD_USERNAME] = username
            fields[self.FIELD_PASSWORD] = password

    ## エラー情報設定処理.
    #  @param self オブジェクトポインタ.
    #  @param code エラー情報.
    #  @return なし.
    def _set_failure_for_response_code(self, code):
        if code == CurlResultHandler.HTTP_CONFLICT\
                or code == CurlResultHandler.HTTP_INVALID_REQUEST:
            self.failure_reason = STATUS_ERROR_CAPACITY
        elif code == CurlResultHandler.HTTP_UNAUTHORIZED\
                or code == CurlResultHandler.HTTP_FORBIDDEN:
            self.failure_reason = STATUS_ERROR_AUTH

    ## データ転送開始処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルのURL.
    #  @param listnum 転送元ファイルのURLのインデックス番号.
    #  @return True:正常終了 / False:異常終了.
    def _start_url(self, url, listnum):
        lp("start URL for Ingest Gateway transfer")

        # 現在時刻を開始時刻に設定する.
        self.start_time = time()

        # シーケンスNo.に0を設定する.
        self.chunks_sent = 0 # Used for seq_no: 0 based.

        # Check size of file in bytes on ingest gateway
        # URLからファイル名を取得する.
        self.filename = _url2filename(url)

        # Connect and read size of the current file.
        with JobResultHandler(self, "preparing to send " + self.filename) as result_handler:
            self.curl.setopt(pycurl.UPLOAD, 0)
            self.curl.setopt(pycurl.URL, self.cloud_service + self.END_POINT_PREPARE)
            fields = { self.FIELD_SYSTEMID : self.system_id,
                    self.FIELD_FILESIZE : str(self.filesize),
                    self.FIELD_TIME_SYNC : str(time()),
                    self.FIELD_FILENAME : self.filename }
            self._add_auth_fields(fields)
            self.curl.setopt(pycurl.POSTFIELDS, urllib.parse.urlencode(fields))
            self.curl.perform()

        if result_handler.passed:
            val = result_handler.getvalue()
            json_data = json.loads(val)
            self.filesize_already_transferred[listnum] = int(json_data.get(self.FIELD_FILESIZE, 0)) if self.resumable else 0
        else:
            self._set_failure_for_response_code(result_handler.response_code)

        lp("Filesize already transferred read/set as: " + str(self.filesize_already_transferred[listnum]))

        return result_handler.passed

    ## ファイル本体送信準備処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _prepare_to_send_file_body(self):
        # Prepare pycurl for chunk uploading
        self.curl.setopt(pycurl.PUT, 1)
        self.curl.setopt(pycurl.UPLOAD, 1)

        self.fields = { self.FIELD_SYSTEMID : self.system_id,
                      self.FIELD_FILENAME    : self.filename }
        self._add_auth_fields(self.fields)

    ## 転送ブロックサイズ設定処理.
    #  @param self オブジェクトポインタ.
    #  @param last_chunk_transfer_time 前回のブロック転送処理時間.
    #  @return なし.
    def __set_chunk_size(self, last_chunk_transfer_time):
        # Guard against divide by zero: If transfer is this fast, don't need to worry about chunk size!
        if last_chunk_transfer_time < 0.001:
            self.chunksize = self.DEFAULT_CHUNK_SIZE
        else:
            # Calculate chunk size for transferring it in the ideal time (e.g. 10s), based on last transfer time.
            new_chunk_size = int(self.chunksize * int(self.IDEAL_CHUNK_TRANSFER_TIME / last_chunk_transfer_time))
            # Guards to limit within sensible size.
            if new_chunk_size > self.MAX_CHUNK_SIZE:
                new_chunk_size = self.MAX_CHUNK_SIZE
            elif new_chunk_size < self.MIN_CHUNK_SIZE:
                new_chunk_size = self.MIN_CHUNK_SIZE
            lp("Chunk transferred in: " + str(last_chunk_transfer_time) + "s. (" +
               str(int(self.chunksize / (1000*last_chunk_transfer_time))) + " KB/s). Chunk size changed to: " +
               str(new_chunk_size))
            self.chunksize = new_chunk_size

    # Override to process chunk with pycurl using our ChunkWrapper
    ## ブロック転送処理.
    #  @param self オブジェクトポインタ.
    #  @param chunk 転送ブロック.
    #  @param listnum 転送元ファイルのURLのインデックス番号.
    #  @return True:正常終了 / False:異常終了.
    def _process_chunk(self, chunk, listnum):
        passed = False
        operation_start_time = time()
        chunk_len = len(chunk)
        adapt_chunksize = self.USE_ADAPTIVE_CHUNKSIZE
        if self.USE_MULTI_CONNECT and chunk_len >= self.MIN_MULTI_CONNECTIONS_SIZE:
            self.multi_connections = max(min(int(round(float(chunk_len)/self.CHUNK_SIZE_PER_CONNECTION)),\
                    self.MAX_CONNECTIONS), 2) if self.USE_VARIABLE_MULTI_CONNECT else self.FIXED_CONNECTIONS
            lp("Sending chunk " + str(self.chunks_sent + 1) + " of size " + str(len(chunk)) + " over "
               + str(self.multi_connections) + " connections")
            passed = self.__process_chunk_multi(chunk, listnum)
            adapt_chunksize = adapt_chunksize and (chunk_len == self.chunksize)
        else:
            # POST the chunk, with offset to tell the gateway where it sits in the file.
            with JobResultHandler(self, "processing chunk offset " + str(self.filesize_already_transferred[listnum])) as result_handler:
                self.fields[self.FIELD_FILE_OFFSET] = str(self.filesize_already_transferred[listnum])
                if self.USE_MULTI_CONNECT:
                    self.fields[self.FIELD_SEQ_NO] = str(self.chunks_sent)
                fields_url_suffix = urllib.parse.urlencode(self.fields)
                self.curl.setopt(pycurl.URL, self.cloud_service + self.END_POINT_UPLOAD_CHUNK + '?' + fields_url_suffix)

                chunk_handler = ChunkWrapper(chunk)
                lp("Sending chunk " + str(self.chunks_sent + 1) + " of size " + str(chunk_handler.get_size()))
                self.curl.setopt(pycurl.READFUNCTION, chunk_handler.read)
                self.curl.setopt(pycurl.INFILESIZE, chunk_handler.get_size())
                self.curl.perform()
                self.chunks_sent = self.chunks_sent + 1

                # Update the chunk size (if the file's bigger than a chunk and not at the end).
                adapt_chunksize = adapt_chunksize and (chunk_handler.get_size() == self.chunksize)
            passed = result_handler.passed
            if not passed:
                self._set_failure_for_response_code(result_handler.response_code)

        if passed and adapt_chunksize:
            operation_duration = time() - operation_start_time
            self.__set_chunk_size(operation_duration)

        return passed

    ## ブロック多重転送処理.
    #  @param self オブジェクトポインタ.
    #  @param chunk 転送ブロック.
    #  @param listnum 転送元ファイルのURLのインデックス番号.
    #  @return True:正常終了 / False:異常終了.
    def __process_chunk_multi(self, chunk, listnum):
        # Set up multi-connection pyCurl if not already done.
        if not self.multi_curl:
            self.multi_curl = pycurl.CurlMulti()
            if hasattr(self.multi_curl, "setopt"):
                self.multi_curl.setopt(pycurl.M_MAXCONNECTS, self.MAX_CONNECTIONS + 2)
            else:
                ep("Old version of PyCurl... can't set maximum connections.")
        current_conns = len(self.multiconn_curls)
        if self.multi_connections > current_conns:
            for conn in range(current_conns, self.multi_connections):
                #lp("SETTING UP CONNECTION " + str(conn))
                c = pycurl.Curl()
                c.setopt(pycurl.SHARE, self.curl_share) # Share the cookie (ideally also the SSL connection).
                c.result_handler = CurlResultHandler(c)
                _set_curl_options(c)
                c.setopt(pycurl.PUT, 1)
                c.setopt(pycurl.UPLOAD, 1)
                self.multiconn_curls.append(c)     # Keep separate list since adding to multiCurl doesn't ref. count.

        # Now modify curl set for this particular transaction.
        part_len = int(len(chunk) / self.multi_connections)
        #print "Sending multiconn chunk of size " + str(len(chunk)) + " in " + str(self.multi_connections) + \
        #        " parts each of size " + str(part_len)
        chunk_handlers = []
        conn_offset = 0
        for conn in range(0, self.multi_connections):
            self.fields[self.FIELD_FILE_OFFSET] = str(self.filesize_already_transferred[listnum] + conn_offset)
            self.fields[self.FIELD_SEQ_NO] = str(self.chunks_sent + conn)
            fields_url_suffix = urllib.parse.urlencode(self.fields)
            url = self.cloud_service + self.END_POINT_UPLOAD_CHUNK + '?' + fields_url_suffix
            c = self.multiconn_curls[conn]
            c.setopt(pycurl.URL, url)
            # We want last connection to have remainder of chunk, otherwise equal split.
            chunk_handler = ChunkWrapper(chunk[conn_offset : conn_offset + part_len]
                                         if conn < self.multi_connections - 1 else chunk[conn_offset :])
            handled_chunk_size = chunk_handler.get_size()
            c.setopt(pycurl.INFILESIZE, handled_chunk_size)
            c.setopt(pycurl.READFUNCTION, chunk_handler.read)
            chunk_handlers.append(chunk_handler)       # Keep ref. separate to stop cleanup.
            conn_offset = conn_offset + part_len
            self.multi_curl.add_handle(c)

        # Start of multi transaction
        while 1:
            ret, _ = self.multi_curl.perform()
            if ret != pycurl.E_CALL_MULTI_PERFORM:
                break

        result = True

        self.chunks_sent = self.chunks_sent + self.multi_connections

        # Check for curl objects which have terminated.
        num_processed = 0
        while num_processed < self.multi_connections:
            ret = self.multi_curl.select(1.0)
            if ret == -1:
                continue
            while 1:
                num_q, ok_list, err_list = self.multi_curl.info_read()
                for c in ok_list:
                    c.result_handler.decode_http_response(c)
                    self.multi_curl.remove_handle(c)
                    if not c.result_handler.passed and result:
                        message = "Multi-connection upload failed: [%s - %s (%s)]" % (c.result_handler.response, 
                                            c.result_handler.response_title, c.result_handler.response_message)
                        ep(message)
                        c.result_handler.set_upload_job_result(self, str(c.result_handler.response_code), message)
                        self._set_failure_for_response_code(c.result_handler.response_code)
                        result = False
                for c, errno, errmsg in err_list:
                    self.multi_curl.remove_handle(c)
                    if result:
                        ep("Multi-connection upload failed: error " + str(errno) + " ('" + errmsg + "')")
                        c.result_handler.set_upload_job_result(self, str(errno), errmsg)
                        result = False
                num_processed = num_processed + len(ok_list) + len(err_list)
                if num_q == 0:
                    break
            while 1:
                ret, _ = self.multi_curl.perform()
                if ret != pycurl.E_CALL_MULTI_PERFORM:
                    break
        return result

    ## データ転送終了処理.
    #  @param self オブジェクトポインタ.
    #  @param url 転送元ファイルURL.
    #  @param completed_ok 終了結果(True:正常終了 / False:異常終了).
    #  @param listnum 転送元ファイルのURLのインデックス番号.
    #  @return True:正常終了 / False:異常終了.
    def _end_url(self, url, completed_ok, listnum):
        passed = False
        lp("Ingest Gateway end URL")

        # Send GET message to gateway, indicating file completion.
        if completed_ok:
            with JobResultHandler(self, "checking in file") as result_handler:
                lp("Checking in file - size " + str(self._get_total_transferred_byte())
                   + " sent in " + str(self.chunks_sent) + " chunks.")
                self.curl.setopt(pycurl.UPLOAD, 0)
                self.curl.setopt(pycurl.URL, self.cloud_service + self.END_POINT_UPLOAD_COMPLETE)

                # Include file size in fields to allow basic check that the file has arrived safely.
                fields = { self.FIELD_SYSTEMID : self.system_id,
                        self.FIELD_FILENAME : self.filename,
                        self.FIELD_FILESIZE : str(self.filesize_already_transferred[listnum]) }
                self._add_auth_fields(fields)

                self.curl.setopt(pycurl.POSTFIELDS, urllib.parse.urlencode(fields))
                self.curl.perform()
            passed = result_handler.passed
            if not passed:
                self._set_failure_for_response_code(result_handler.response_code)
        else:
            lp("Not checking in")
            passed = True

        elapsed = time() - self.start_time
        # only record times for files > 256KB
        if self.OUTPUT_SPEED_RESULT and self.filesize > 256 * 1024:
            separator = "\t"
            time_str = ("%.2f" % elapsed) + "s"
            mbitsrate = (self.filesize * 8) / (1024 * 1024 * elapsed)
            mbytesrate = self.filesize / (1024 * 1024 * elapsed)
            rate_str = ("%.2f" % mbitsrate) + "MBit/s" + separator + ("%.2f" % mbytesrate) + "MB/s"
            output = self.filename + separator + str(self.filesize) + separator +\
                    time_str + separator + rate_str
            lp("UPLOAD SPEED TEST RESULTS")
            lp(output)
            if self.OUTPUT_SPEED_TO_FILE:
                try:
                    with open ('wa_upload_speed_results.txt', 'a') as times_file:
                        times_file.write(output + "\n")
                except Exception as ex:
                    ep(ex)

        return passed

    ## 転送終了処理.
    #  @param self オブジェクトポインタ.
    #  @return なし
    def _end_transfer(self):
        lp("ending Ingest Gateway transfer")
        self.curl.reset()
        self.curl.close()
        self.curl = None
        if self.multi_curl:
            self.multi_curl.close()
            self.multi_curl = None
        for c in self.multiconn_curls:
            c.close()
        self.multiconn_curls = []

        # 接続用の証明書ファイルを削除する.
        _delete_ca_file()
