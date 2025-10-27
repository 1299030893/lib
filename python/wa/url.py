# -*- coding: utf-8 -*-
import re , base64
import pycurl,io
import traceback
import urllib.request, urllib.parse, urllib.error
import subprocess
from log import ep
from database import *
import wa
import fcntl
import json

PASSWROD_ENCRYPT_SUPPORT_MODEL = ["LYNX", "COUGAR", "OCELOT"]
# password情報の揮発領域
SECURITY_CREDENTIALS = "/tmp/wa/security_credentials.json"

## 証明書取得処理.
#  @return 証明書.
def get_credential_cam():
    return ("kfja34@vg7xdsiuwsc7cvwergt(5f6ji9gn", "4fd6#scae8v8vjpp3cg3u?xw4qf442cbids")

## FTP認証取得処理.
#  @return username,password
def get_FTPAuthorizationHeader_cam():
    db = db_factory()
    get_modelid_sql = "select value from properties where key = 'wa.ModelId'"
    sql = "select key, value from properties where \
        key in ('Security.Credential#cam.key', 'Security.Credential#cam.value')"

    model_id = db.execute(get_modelid_sql).fetchall()[0][0]
    cur = db.execute(sql)
    (username,password) = get_credential_cam()
    # 暗号化対応機種の場合
    if model_id in PASSWROD_ENCRYPT_SUPPORT_MODEL:
        # DIADEMPRO-44132対応
        # 本来security_credentials.json内の情報を全てPWECを経由して取得する設計だが、
        # PWECを経由すると処理時間増加となってしまい、本体Basic認証に失敗する。
        # そのため、本箇所では例外的に直接ファイルから情報を取得する。
        password_info = read_json_file(SECURITY_CREDENTIALS)
        # パスワード復号済みフラグを取得
        decryption_status = password_info.get(wa.WA_PASSWORD_DECRYPTION_STATUS,"")
        #パスワードが復号済みの場合
        if decryption_status == wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED:
            username = password_info.get(wa.SECURITY_CREDENTIAL_WA_KEY,"")
            password = password_info.get(wa.SECURITY_CREDENTIAL_WA_VALUE,"")
        # パスワード未復号の場合
        else:
            cur = db.execute(sql)
            try:
                for record in cur:
                    k, v = record
                    if k.endswith("key"):
                        username = v
                    elif k.endswith("value"):
                        password = v
            except Exception as e:
                ep(str(e))
    # 暗号化対応機種以外の場合
    else:
        cur = db.execute(sql)
        try:
            for record in cur:
                k, v = record
                if k.endswith("key"):
                    username = v
                elif k.endswith("value"):
                    password = v
        except Exception as e:
            ep(str(e))
    db.close()
    return (username,password)

## Basic認証ヘッダーボディ取得処理.
#  @return 認証ヘッダーボディ
def get_HTTPAuthorizationHeader_cam():
    (username,password) = get_FTPAuthorizationHeader_cam()
    authval = "Basic " + (base64.b64encode(("%s:%s" % (username , password)).encode())).decode()
    return authval

## ホスト名取得処理.
#  @return ホスト名(IPアドレス).
def get_hostname_cam():
    return "169.254.100.10"

# ----

prog_get_url_info = re.compile("^(.+)://(?:([^/]+)/([^/]+)(/[^?]+)|([^?]+))\??(.+)?$")

## URL情報パース処理.
#  @param url 転送元ファイルURL.
#  @return 処理スキーム、ホスト名、メディア種別、パス名、クエリストリングを返す.
def get_url_info(url):
    matches = prog_get_url_info.match(url)
    
    try:
        scheme, host, media, path, path2, qstr = matches.groups()
        params = {}
        if qstr:
            for assoc in qstr.split("&"):
                if assoc.find("=") != -1:
                    k, v = assoc.split("=")
                    params[k] = v
        if scheme.lower() == "ftp" and host:
            path2 = "/" + media + path
            media = ""
            path = ""
        return scheme.lower(), host, media, path or path2, params
    except Exception as e:
        ep(str(e))
        
    return "", "", "", "", {}

## URL情報パース処理(URLデコード済みで取得).
#  @param url 転送元ファイルURL.
#  @return 処理スキーム、ホスト名、メディア種別、パス名、クエリストリングを返す.
def get_url_info_of_decode_url(url):
    res = ["", "", "", "", {}]
    res[0], res[1], res[2], res[3], res[4] = get_url_info(url)
    for i in range(len(res)):
        if res[i] and isinstance(res[i], dict):
            for key in ["inFrame", "outFrame", "destClipName", "lastUpdate", "umid", "videoType"]:
                res[i][key] = urllib.parse.unquote(res[i][key])
        elif res[i]:
        	res[i] = urllib.parse.unquote(res[i])
    return res[0], res[1], res[2], res[3], res[4]

def httpGetCAM(path):
    try:
        camurl="http://"+get_hostname_cam()+path
        (username,password) = get_FTPAuthorizationHeader_cam()
        bufh = io.BytesIO()
        buf = io.BytesIO()
        curl_p = pycurl.Curl()
        curl_p.setopt(pycurl.VERBOSE, 0)
        curl_p.setopt(pycurl.URL, camurl)
        curl_p.setopt(pycurl.TIMEOUT, 10)
        curl_p.setopt(pycurl.CONNECTTIMEOUT, 10)
        curl_p.setopt(pycurl.HTTPAUTH, curl_p.HTTPAUTH_DIGEST)
        curl_p.setopt(pycurl.USERPWD, username + ":" + password)
        curl_p.setopt(pycurl.HEADERFUNCTION, bufh.write)
        curl_p.setopt(pycurl.WRITEFUNCTION, buf.write)
        curl_p.perform()
        curl_p.close()
        bufh.seek(0)
        buf.seek(0)
    except Exception as e:
        ep(traceback.format_exc())
        return (False,False)
    return (bufh , buf)

def httpPostCAM(path,postdata):
    try:
        list_postdata_work1 = list(postdata[0])
        list_postdata_work2 = list(list_postdata_work1[1])
        list_postdata_work2[3] = postdata[0][1][3].encode("UTF-8")
        list_postdata_work1[1] = tuple(list_postdata_work2)
        postdata[0] = tuple(list_postdata_work1)
        camurl="http://"+get_hostname_cam()+path
        (username,password) = get_FTPAuthorizationHeader_cam()
        bufh = io.BytesIO()
        buf = io.BytesIO()
        curl_p = pycurl.Curl()
        curl_p.setopt(pycurl.VERBOSE, 0)
        curl_p.setopt(pycurl.URL, camurl)
        curl_p.setopt(pycurl.TIMEOUT, 10)
        curl_p.setopt(pycurl.CONNECTTIMEOUT, 10)
        curl_p.setopt(pycurl.POST, True)
        curl_p.setopt(pycurl.HTTPPOST,postdata)
        curl_p.setopt(pycurl.CUSTOMREQUEST, "POST")
        curl_p.setopt(pycurl.HTTPAUTH, curl_p.HTTPAUTH_DIGEST)
        curl_p.setopt(pycurl.USERPWD, username + ":" + password)
        curl_p.setopt(pycurl.WRITEFUNCTION, buf.write)
        curl_p.setopt(pycurl.HEADERFUNCTION, bufh.write)
        curl_p.perform()
        curl_p.close()
    except Exception as e:
        ep(traceback.format_exc())
        return (False,False)
    return (bufh , buf)

def ftpGetPDW(path):
    camurl="ftp://"+get_hostname_cam()+path
    username , password = get_FTPAuthorizationHeader_cam()
    bufh = io.BytesIO()
    buf = io.BytesIO()
    try:
        curl_p = pycurl.Curl()
        curl_p.setopt(pycurl.VERBOSE, 0)
        curl_p.setopt(pycurl.URL, camurl)
        curl_p.setopt(pycurl.USERNAME, username)
        curl_p.setopt(pycurl.PASSWORD, password)
        curl_p.setopt(pycurl.TIMEOUT, 10)
        curl_p.setopt(pycurl.CONNECTTIMEOUT, 10)
        curl_p.setopt(pycurl.HEADERFUNCTION, bufh.write)
        curl_p.setopt(pycurl.WRITEFUNCTION, buf.write)
        curl_p.perform()
        curl_p.close()
        bufh.seek(0)
        buf.seek(0)
        return (bufh , buf)
    except Exception as e:
        ep(traceback.format_exc())
        code = "50305 NG:GENERAL " + str(e)
        if str(e)[0] == 28 : # CURLE_OPERATION_TIMEDOUT (28)
          code = "50306 NG:STATE ERROR"
        elif str(e)[0] == 78 : # CURLE_REMOTE_FILE_NOT_FOUND (78)
          code = "50311 NG:NOT FOUND"
        elif str(e)[0] == 67 : # CURLE_LOGIN_DENIED (67)
          h = bufh.getvalue()
          if b"530 Not logged in.\r\n" in h :
            code = "50316 NG:Camera Unauthorized"
          elif b"530 Not logged in. No mounted media. code=1002\r\n" in h :
            code = "50310 NG:MEDIA EJECTED"
          elif b"530 Not logged in. Not network mode. code=1003\r\n" in h :
            code = "50306 NG:STATE ERROR"
          elif b"530 Not logged in. Rejected for current operational state. code=1004\r\n" in h :
            code = "50306 NG:STATE ERROR"
        return ( "Status: 503",code )

def checkCameraStatusPMW(path="both"):
  retcode = ""
  try:
    head,body = httpGetCAM("/cgi-bin/camerastatus.cgi")
    if(head) : 
      h = parseHttpResponseHeader(head.getvalue().decode())
      if "401 Unauthorized" in h : 
        retcode = "Status: 503\r\n\r\n50316 NG:Camera Unauthorized"
      else : 
        buf = body.getvalue()
        if "/A/" == path[:3]:
          if b"SlotInformation slot=\"A\" status=\"unmounted\"" in buf :
            retcode = "Status: 503\r\n\r\n50310 NG:MEDIA EJECTED"
        elif "/B/" == path[:3]:
          if b"SlotInformation slot=\"B\" status=\"unmounted\"" in buf :
            retcode = "Status: 503\r\n\r\n50310 NG:MEDIA EJECTED"
        else :
          if b"SlotInformation slot=\"A\" status=\"unmounted\"" in buf and \
             b"SlotInformation slot=\"B\" status=\"unmounted\"" in buf :
            retcode = "Status: 503\r\n\r\n50310 NG:MEDIA EJECTED"
  except:
    retcode = "Status: 503\r\n\r\n50305 NG:GENERAL"
  ep(retcode)
  return retcode
  
## jsonファイルの読み込み処理
#  @param target_file 対象ファイル.
#  @return str_json 対象ファイルの内容.
def read_json_file(target_file):
  str_json = {}

  # データ通信のループ処理でコールされる場合のオーバーヘッドを考慮し、
  # ファイル存在確認は省略してエラーハンドリングで担保する
  try:
      with open(target_file, 'r') as file:
          try:
              fcntl.flock(file, fcntl.LOCK_SH)
              if os.path.getsize(target_file) > 0:
                  str_json = json.load(file)
          except Exception as e:
              wa.ep(str(e))
          finally:
              fcntl.flock(file, fcntl.LOCK_UN)
  except IOError:
      wa.lp('can\'t open ' + target_file)

  return str_json

## HTTPレスポンスヘッダ(認証リトライ時)のパース処理.
#  @param header HTTPレスポンスヘッダ.
#  @return parseheader 最後のHTTPレスポンスヘッダ.
def parseHttpResponseHeader(header):
  # Pycurlで認証必要な相手に要求した場合、認証リトライ込みで2回レスポンスが入るため.
  # 複数のレスポンスヘッダが入っている場合に最後のヘッダのみを取り出す.

  parse_str = "\r\n\r\n"
  lastindex = len(header) - len("\r\n\r\n\r\n\r\n")

  # 最後のヘッダの先頭を探索してパース
  parseheader = header
  indexpos = parseheader.rfind(parse_str, 0, lastindex)
  if -1 != indexpos : parseheader = parseheader[indexpos + len(parse_str):]

  return parseheader