# -*- coding: utf-8 -*-

import wa

import json
import os
import traceback
import fcntl
import sys
import re
import subprocess
import time
import datetime
import base64 
import threading
import signal

# ----

# 内部エラー
INTERNAL_ERROR = 50
# password情報の揮発領域
SECURITY_CREDENTIALS = "/tmp/wa/security_credentials.json"
# パスワード暗号化対象機種
PASSWROD_ENCRYPT_SUPPORT_MODEL = ["LYNX", "COUGAR", "OCELOT"]
# 暗号化情報のSALT
SAV_ENC_SALT = "@SAV"

# 暗号鍵情報の揮発領域
SAV_ENC_PRIKEY_PATH = "/tmp/wa/savona_enc_privatekey.pem"
SAV_ENC_PUBKEY_PATH = "/tmp/wa/savona_enc_publickey.pem"
SAV_ENC_COMKEY_PATH = "/tmp/wa/savona_enc_common.key"
# 暗号化情報の揮発領域
SAV_ENC_TMP_PATH = "/tmp/wa/savona_enc_tmp"
SAV_DEC_TMP_PATH = "/tmp/wa/savona_dec_tmp"

# 難読化鍵ファイルのパス
OBFUSCATED_COMMON_KEY_PATH = "/tmp/wa/obfuscated_common_key16.base64"
OBFUSCATED_PUBLIC_KEY_PATH = "/tmp/wa/obfuscated_public_key.base64"

# ----
## jsonファイルの書き込み処理
#  @param self オブジェクトポインタ.
#  @param target_file 対象ファイル.
#  @param str_json json文字列
#  @return なし.
def write_json_file(target_file, str_json):
    with open(target_file, 'w') as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX)
            if str_json:
                json.dump(str_json,file)
        except Exception as e:
            wa.ep(str(e))
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)

## jsonファイルの読み込み処理
#  @param self オブジェクトポインタ.
#  @param target_file 対象ファイル.
#  @return なし.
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

## 鍵ファイルの読み込み処理
#  @param self オブジェクトポインタ.
#  @param target_file 対象ファイル.
#  @return なし.
def read_key_file(target_file):
    key = ""
    try:
        with open(target_file, 'r') as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX)
                key = file.read()
            except Exception as e:
                wa.ep(str(e))
            finally:
                fcntl.flock(file, fcntl.LOCK_UN)
    except IOError:
        wa.lp('can\'t open ' + target_file)

    return key

## 難読化キーファイル書き込み処理
#  @param key キー種別.
#  @param param パラメータ辞書.
#  @return なし.
def write_obfuscated_key_file(key, param):
    if key == wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY:
        try:
            # ディレクトリが存在しない場合は作成
            os.makedirs(os.path.dirname(OBFUSCATED_COMMON_KEY_PATH), exist_ok=True)
            with open(OBFUSCATED_COMMON_KEY_PATH, "w") as f:
                f.write(param.get(key,""))
            wa.lp("Obfuscated common key saved to: " + OBFUSCATED_COMMON_KEY_PATH)
        except Exception as e:
            wa.ep("Failed to save obfuscated common key: " + str(e))
    
    if key == wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY:
        try:
            # ディレクトリが存在しない場合は作成
            os.makedirs(os.path.dirname(OBFUSCATED_PUBLIC_KEY_PATH), exist_ok=True)
            with open(OBFUSCATED_PUBLIC_KEY_PATH, "w") as f:
                f.write(param.get(key,""))
            wa.lp("Obfuscated public key saved to: " + OBFUSCATED_PUBLIC_KEY_PATH)
        except Exception as e:
            wa.ep("Failed to save obfuscated public key: " + str(e))

## パスワード復号確認処理
#  @param self オブジェクトポインタ.
#  @param msg 受信したメッセージ.
#  @return 復号済みの場合:"success", 未復号:"failure".
def check_decrypted_form_sh():
    password_info = read_json_file(SECURITY_CREDENTIALS)
    ret = password_info.get(wa.WA_PASSWORD_DECRYPTION_STATUS,"")
    return ret

## 揮発領域のパスワード値取得
#  @param msg 取得するパスワードのKey名.
#  @return なし
def get_properties_form_sh(key):
    password_info = read_json_file(SECURITY_CREDENTIALS)
    ret = password_info.get(key,"")
    print(ret)


## 暗号化対応制御クラス.
class password_encrypt_ctrl(wa.client):
    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __init__(self):
        wa.client.__init__(self, "PWEC")

        # Notify通知対象のパラメータリスト
        self.target_notify_param = [
            wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE, # KeyはDBから取得.
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE,
            wa.SYSTEM_NETWORK_PRIVATEKEY_CRED,
            wa.SYSTEM_NETWORK_PUBLICKEY_STATUS_CRED,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_PASS,
            wa.SECURITY_REQUEST_NOTIFY_FIRMWARE_OBFUSCATEDKEY,
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY,
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY,
        ]

        # Notifyで同時通知するパラメータ辞書
        self.target_notify_param_pair = {
            wa.SECURITY_CREDENTIAL_WA_KEY:wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_WA_VALUE:wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_CAM_KEY:wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_CAM_VALUE:wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_GOSSID_KEY:wa.SECURITY_CREDENTIAL_GOSSID_VALUE,
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE:wa.SECURITY_CREDENTIAL_GOSSID_KEY,
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY:wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE:wa.SECURITY_CREDENTIAL_PREFSSID_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY:wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE:wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY:wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE:wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY:wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE:wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY:wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE:wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
        }

        # Notify通知対象のパラメータのtype辞書
        self.notify_param_type = {
            wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_WM_ENABLED:"string",
            wa.SECURITY_CREDENTIAL_WA_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_WA_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_CAM_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_CAM_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_GOSSID_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY:"mapk",
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE:"mapv",
            wa.SECURITY_CREDENTIAL_LATESTUPDATED_WA:"map",
            wa.SYSTEM_NETWORK_PRIVATEKEY_CRED:"mapbin",
            wa.SYSTEM_NETWORK_PUBLICKEY_STATUS_CRED:"map",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_USER:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_PASS:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_USER:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_PASS:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_USER:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_PASS:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_USER:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_PASS:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_USER:"mapbin",
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_PASS:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_USER:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_PASS:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_USER:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_PASS:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_USER:"mapbin",
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_PASS:"mapbin",
            wa.SECURITY_REQUEST_NOTIFY_FIRMWARE_OBFUSCATEDKEY:"string",
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY:"string",
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY:"string",
        }

        # Notify通知暗号化対象のパラメータの変換辞書
        self.notify_param_enc_conv_map = {
            wa.SECURITY_CREDENTIAL_WA_KEY:wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_USER,
            wa.SECURITY_CREDENTIAL_WA_VALUE:wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_PASS,
            wa.SECURITY_CREDENTIAL_CAM_KEY:wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_USER,
            wa.SECURITY_CREDENTIAL_CAM_VALUE:wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_PASS,
            wa.SECURITY_CREDENTIAL_GOSSID_KEY:wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_USER,
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE:wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_PASS,
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY:wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_USER,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE:wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_PASS,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY:wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_USER,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE:wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_PASS,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_USER,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_PASS,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_USER,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_PASS,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_USER,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE:wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_PASS,
        }

        # Set復号化対象のパラメータの変換辞書
        self.notify_param_dec_conv_map = {
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_USER:wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_PASS:wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_USER:wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_PASS:wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_USER:wa.SECURITY_CREDENTIAL_GOSSID_KEY,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_PASS:wa.SECURITY_CREDENTIAL_GOSSID_VALUE,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_USER:wa.SECURITY_CREDENTIAL_PREFSSID_KEY,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_PASS:wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_USER:wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_PASS:wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_USER:wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_PASS:wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_USER:wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_PASS:wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_USER:wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_PASS:wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE,
        }

        # 暗号化通知時にNETAに転送する値のリスト
        self.target_neta_set_param = [
            wa.SECURITY_CREDENTIAL_GOSSID_KEY,
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE
        ]

        # 揮発領域への書き込み対象のパラメータリスト
        self.target_write_param = [
            wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED,
            wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY, # Notifyはしないが暗号化通知のため保管.
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,
            wa.SECURITY_CREDENTIAL_GOSSID_KEY,
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
            wa.SECURITY_CREDENTIAL_CCM_UPLOAD_KEY,
            wa.SECURITY_CREDENTIAL_CCM_UPLOAD_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_WA_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CAM_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_GOSSID_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_PREFSSID_PASS,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_USER,
            wa.SECURITY_CREDENTIAL_ENCRYPTED_CCM_CURRENT_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET1_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET2_PASS,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_USER,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL_FTP_PRESET3_PASS,
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY,
            wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY,
        ]

        # upload_setting(ftp)設定値のリスト
        self.ftp_upload_settings_param = [
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE
        ]

        # upload_setting(NCM:RX)設定値のリスト
        self.ncm_upload_settings_param = [
            wa.SECURITY_CREDENTIAL_CCM_UPLOAD_KEY,
            wa.SECURITY_CREDENTIAL_CCM_UPLOAD_VALUE
        ]

        # 排他状態通知リスト
        self.notify_status_param = [
            wa.SECURITY_CREDENTIAL_ENCRYPTED,
            wa.SECURITY_UNSAVED_CREDENTIAL,
            wa.NETWORK_SERVICE_UPLOAD_CREDENTIAL
        ]

        # EMMA暗号化対応機能の有無フラグ
        self.emma_encrypt_function_enbabled = False

        # 認証情報ファイルの揮発領域書き込み排他mutex
        self.passwdfile_mutex = threading.Lock()

        # 秘密鍵の生成状態
        self.is_generate_privatekey = False

        # 秘密鍵生成スレッド
        self.generate_enc_key_th = None

        # 秘密鍵生成プロセス
        self.gen_pri_process = None

        # ファームウェア難読化キー取得フラグ
        self.firmware_obfuscatedkey_notified = False

    ## 暗号化制御開始処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def on_accept(self):
        # password情報の揮発領域を新規作成する
        with open(SECURITY_CREDENTIALS, "w"):
            pass

        # パスワード管理ファイルを初期化
        str_json= {wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED:wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED_UNSUPPORTED,
                   wa.WA_PASSWORD_DECRYPTION_STATUS:wa.WA_PASSWORD_DECRYPTION_STATUS_UNDECRYPTED}
        write_json_file(SECURITY_CREDENTIALS,str_json)

    ## ファイル転送制御終了処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 未使用.
    #  @return 送信元スレッドへの応答メッセージ.
    def terminate(self, msg):
        self.set_terminate()

        return self.make_response(msg)

# ---------------------------------------------------------------------------
# setprop override

    ## 属性設定要求処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信メッセージ.
    #  @return レスポンス辞書.
    def set_properties(self, msg):
        param = msg.get("param")
        # 送信スレッドへの応答メッセージ
        response = {}
        # Notify通知するパラメータ
        notify_param = {}

        if param:
            wa.lp_filter_set_properties_msg("param : " + str(param))

            # 認証情報ファイルの書き込み排他のmutex取得(現在は最長1secで処理完了するが、余裕をもってTimeout3secで設定)
            self.passwdfile_mutex.acquire(True,3)

            # 揮発領域からパスワード設定値を取得
            prop = read_json_file(SECURITY_CREDENTIALS)

            # EMMA暗号化対応機能の有無フラグ設定要求の場合
            if wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED in param:
                self.emma_encrypt_function_enbabled = True
                # WMの暗号化機能ありを通知
                prop[wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED] = param.get(wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED)
                # WMの暗号化機能ありを通知
                notify_param[wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_WM_ENABLED] = wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_WM_ENABLED_SUPPORTED
                # 揮発領域にEMMAの機能の有無を保存
                write_json_file(SECURITY_CREDENTIALS,prop)
                param.pop(wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_EMMA_ENABLED)
                
                # EMMA暗号化機能が有効になったタイミングで難読化キー要求通知を送信
                if not self.firmware_obfuscatedkey_notified:
                    self.firmware_obfuscatedkey_notified = True
                    obfuscatedkey_notify_param = {wa.SECURITY_REQUEST_NOTIFY_FIRMWARE_OBFUSCATEDKEY: ""}
                    self._send_notify(obfuscatedkey_notify_param)

            # 暗号化対応機種 and EMMAの暗号化機能有りの場合
            if self.is_ModelId(PASSWROD_ENCRYPT_SUPPORT_MODEL) and self.emma_encrypt_function_enbabled:
                response = self.__set_properties_encrypt(msg, param, prop, notify_param)
                self._write_pass_file()

            # 暗号化対応機種ではない場合
            else:
                response = self.__set_properties_non_encrypt(msg, param, notify_param)

            # 認証情報ファイルの書き込み排他のmutex解放
            self.passwdfile_mutex.release()

            # NETA宛てのParam設定
            for key in self.target_neta_set_param:
                # 未暗号化のSSIDがSetされていた場合はNETAへ通知する値から削除 (STのKeyは除く)
                if (key in param) and (key != wa.SECURITY_CREDENTIAL_PREFSSID_VALUE):
                    del param[key]
                # 未暗号化のSSIDがSetされず、暗号化されたSSIDがNotifyされていた場合はNETAへ復号した値を通知
                elif self.notify_param_enc_conv_map[key] in notify_param:
                    param[key] = prop[key]

            # UPLCへの更新要求可否の確認
            for key in self.ftp_upload_settings_param:
                # UPLCからの値設定時は何もしない
                if key in param:
                    continue
                # 外部からの設定時はUPLCにNotify通知要求
                if self.notify_param_enc_conv_map[key] in param:
                    self.__send_msg_to_uplc()
                    break

            # 設定paramによって行う必要な処理を各プロセスへ委託
            self.__send_msg_to_neta(param)
            self.__send_msg_to_ccmr(param)

        else:
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg, True,
                "set_properties param did not exist " + str(msg))

        # 送信元スレッドへの応答メッセージを返す.
        return response

    ## 暗号化対応機種 and EMMAの暗号化機能有りの更新処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信メッセージ.
    #  @param param 受信した値.
    #  @param prop  現在値のリスト.
    #  @param notify_param 通知する値.
    def __set_properties_encrypt(self, msg, param, prop, notify_param):

        comkey = read_key_file(SAV_ENC_COMKEY_PATH)
        for key in param:
            is_changed = False

            # 揮発領域の設定値を更新
            if (key in self.target_write_param) and ( (key not in prop) or (prop[key] != param.get(key,"")) ):
                # 暗号化された値が設定された場合は追加確認
                if key in self.notify_param_dec_conv_map:
                    # 共通鍵取得失敗時はスキップ
                    if not comkey:
                        wa.ep("key not decrypted")
                        continue

                    # 共通鍵で復号化できない場合はスキップ
                    isdec, decparam = self.__decrypt_aes_128(param.get(key,""), comkey[:32], comkey[32:64])
                    if not isdec:
                        wa.ep("decrypted failed")
                        continue

                    # 復号した値のキーを取得して設定
                    decmapkey = self.notify_param_dec_conv_map[key]
                    prop[decmapkey] = decparam
                    # Notify通知するマップに設定
                    notify_param[decmapkey] = decparam
                    # 同時に通知する値も設定
                    if ((self.notify_param_dec_conv_map[key] in self.target_notify_param_pair.keys())
                         and (self.target_notify_param_pair[decmapkey] in prop)):
                        pairkey = self.target_notify_param_pair[decmapkey]
                        notify_param[pairkey] = prop[pairkey]

                # 揮発領域の設定値を更新し、更新フラグを立てる
                prop[key] = param.get(key,"")
                is_changed = True

            # 難読化キーファイルへの書き込み処理
            if key in [wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY, wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY]:
                write_obfuscated_key_file(key, param)

            # Notify通知する値を設定
            if (key in self.target_notify_param) and (is_changed):
                notify_param[key] = prop[key]
                # 同時に通知する値も設定
                if ((key in self.target_notify_param_pair.keys())
                     and (self.target_notify_param_pair[key] in prop)):
                    pairkey = self.target_notify_param_pair[key]
                    notify_param[pairkey] = prop[pairkey]

            # 暗号化してNotify通知する値を設定
            if (key in self.notify_param_enc_conv_map) and (is_changed):
                # 共通鍵取得成功時のみ処理(鍵生成後にまとめてNotify)
                if comkey:
                    # 暗号化失敗時はスキップ
                    encparam = self.__encrypt_aes_128(prop[key], comkey[:32], comkey[32:64])
                    if not encparam:
                        continue

                    # 暗号化した値を追加
                    prop[self.notify_param_enc_conv_map[key]] = encparam
                    notify_param[self.notify_param_enc_conv_map[key]] = encparam

            # RSA鍵設定要求の場合
            if wa.SYSTEM_NETWORK_PRIVATEKEY_CRED in param:
                # 生成済みの鍵を削除
                notify_status = {}
                self.__delete_key_file()
                self.__set_privatekey_status(False, prop, notify_status, notify_param)
                if notify_status:
                    self.__send_notify_status(notify_status)

                # 秘密鍵を読み込み
                with open(SAV_ENC_PRIKEY_PATH, "w") as f:
                     f.write(param.get(key,""))

                # 公開鍵と共通鍵を生成.
                self.__act_generate_pub_and_com_key()

                # 内部データベースに鍵情報を設定する
                pub_status = "Created" if os.path.exists(SAV_ENC_PUBKEY_PATH) else "Cleared"
                self.__set_property_key_info(pub_status)

                if os.path.exists(SAV_ENC_PUBKEY_PATH):
                    # 暗号化対象の値を更新
                    notify_status.clear()
                    self.__set_privatekey_status(True, prop, notify_status, notify_param)
                    if notify_status:
                        self.__send_notify_status(notify_status)

        # 揮発領域にパスワード情報を更新
        write_json_file(SECURITY_CREDENTIALS,prop)

        # 更新したパスワード情報を通知
        if notify_param:
            self._send_notify(notify_param)

        # 送信元スレッドへの応答メッセージを生成する.
        return self.make_response(msg)

    ##  暗号化対応機種以外の更新処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信メッセージ.
    #  @param param 受信した値.
    #  @param notify_param 通知する値.
    def __set_properties_non_encrypt(self, msg, param, notify_param):
        response = {}
        for key in param:
            # 難読化キーファイルへの書き込み処理
            if key in [wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_ENCRYPTIONKEY, wa.SECURITY_SET_FIRMWARE_OBFUSCATEDKEY_PUBLICKEY]:
                write_obfuscated_key_file(key, param)

            # Notify通知する値を設定
            if key in self.target_notify_param:
                notify_param[key] = param.get(key,"")

            # upload_setting(ftp)設定パラメータの場合
            if key in self.ftp_upload_settings_param:
                self._update_ftp_upload_setting(key,param.get(key,""))

            # upload_setting(NCM)設定パラメータの場合
            if key in self.ncm_upload_settings_param:
                self._update_ncm_upload_setting(key,param.get(key,""))

        # 内部データベースにデータを設定する.
        if self._set_properties(param):
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg)
            self._send_notify(notify_param)
        else:
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg, True,
                "set_properties failed " + str(param))
        return response

    ## 復号全完了時の揮発ファイル更新処理.
    #  @param self オブジェクトポインタ.
    def _write_pass_file(self):
        password_info = read_json_file(SECURITY_CREDENTIALS)
        # パスワード復号フラグが”未復号” かつ 全パスワード復号済みの場合
        if password_info.get(wa.WA_PASSWORD_DECRYPTION_STATUS,"") == wa.WA_PASSWORD_DECRYPTION_STATUS_UNDECRYPTED \
              and self._check_all_password_is_already_decrypt():
            wa.lp("All password decryption completed")
            # 復号済フラグを”復号済み”に設定
            password_info[wa.WA_PASSWORD_DECRYPTION_STATUS] = wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED
            write_json_file(SECURITY_CREDENTIALS,password_info)

            # Password_encryptキーを”暗号化済”に設定する
            with self.get_locked_cur() as cur:
                sql = "update properties set value = \"" + wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_PASSWORD_ENCRYPTED_ENCRYPTED + "\" where key=\"" \
                    + wa.NETWORK_SERVICE_PASSWORD_ENCRYPTION_PASSWORD_ENCRYPTED + "\";"
                cur.execute(sql)

            #DBの特定のパスワード情報を空設定する
            self._clear_all_password_from_db()
            # .htdigestを再生成
            subprocess.call(["/opt/wa/bin/put_htdigest.sh"])

    ## NETAプロセスへの委託処理.
    #  @param self オブジェクトポインタ.
    #  @param param 通知する値.
    def __send_msg_to_neta(self, param):
        # NETAプロセスへ委託する対象のキーの場合
        send_neta_param = {}
        target_neta_param = [
            wa.SECURITY_CREDENTIAL_WA_KEY, \
            wa.SECURITY_CREDENTIAL_WA_VALUE, \
            wa.SECURITY_CREDENTIAL_GOSSID_KEY, \
            wa.SECURITY_CREDENTIAL_GOSSID_VALUE, \
            wa.SECURITY_CREDENTIAL_PREFSSID_KEY, \
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE, \
        ]

        for key in param:
            if key in target_neta_param:
                send_neta_param[key] = param.get(key,"")
        # NETAプロセスに委託するキーがある場合
        if send_neta_param:
            # NETAへ送信
            self._send_set_properties("NETA",send_neta_param)

    ## CCMRプロセスへの委託処理.
    #  @param self オブジェクトポインタ.
    #  @param param 通知する値.
    def __send_msg_to_ccmr(self, param):
        # CCMRプロセスへ委託する対象のキーの場合
        send_ccmr_param = {}
        target_ccmr_param = [
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE
        ]

        for key in param:
            if key in target_ccmr_param:
                send_ccmr_param[key] = param.get(key,"")
        # CCMRプロセスに委託するキーがある場合
        if send_ccmr_param:
            # CCMRへ送信
            self._send_set_properties("CCMR",send_ccmr_param)

    ## UPLCプロセスへの更新通知.
    #  @param self オブジェクトポインタ.
    def __send_msg_to_uplc(self):
        # CCMRへ更新通知送信
        to = "UPLC"
        msg = {
            "msgid": self.get_msgid(),
            "method": to + ".ftp_credential_update",
            "param": {},
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": to
        }

        # メッセージを送信する.
        self.send(msg)

    ## 保存不要データの受信処理/
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    def set_unsaved_properties(self, msg):
        param = msg.get("param")
        if param:
            comkey = read_key_file(SAV_ENC_COMKEY_PATH)
            if not comkey:
                wa.ep("not comkey")
                return
            for key in param:
                if wa.SECURITY_UNSAVED_CREDENTIAL == key:
                    inner_param = param[key]
                    for inkey in inner_param:
                        if ("user_name" not in inner_param[inkey]) and ("password" not in inner_param[inkey]):
                            wa.ep("key not found")
                            continue

                        isdecuser, user = self.__decrypt_aes_128(inner_param[inkey].get("user_name",""), comkey[:32], comkey[32:64])
                        if not isdecuser:
                            wa.ep("username decrypted failed")
                            continue

                        isdecpass, passwd = self.__decrypt_aes_128(inner_param[inkey].get("password",""), comkey[:32], comkey[32:64])
                        if not isdecpass:
                            wa.ep("password decrypted failed")
                            continue

                        set_param = {}
                        set_param["key"] = inkey;
                        set_param["username"] = user;
                        set_param["password"] = passwd;

                        sendmsg = {
                            "msgid": self.get_msgid(),
                            "method": "UPLC.alt.auth",
                            "param": set_param,
                            "error": "NULL",
                            "result": "NULL",
                            "from": self.prefix,
                            "to": "UPLC"
                        }

                        # メッセージを送信する.
                        self.send(sendmsg)

                else:
                    wa.ep("key not suported : " + key)

# ---------------------------------------------------------------------------
# util

    ## パスワード復号確認処理
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return 復号済みの場合:"success", 未復号:"failure".
    def check_decrypted(self, msg):
        ret = {}
        password_info = read_json_file(SECURITY_CREDENTIALS)
        if password_info.get(wa.WA_PASSWORD_DECRYPTION_STATUS,"") == wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED:
            ret = self.make_response(msg)
        else:
            ret = self.make_response(msg,iserror=True, result_str="Password Undecrypted")
        return ret

    ## 揮発領域のパスワード値取得
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return 送信元スレッドへの応答メッセージ..
    def get_properties(self, msg):
        # 取得するパスワードのリスト
        param_list = msg["param"]
        result_val = {}
        password_info = read_json_file(SECURITY_CREDENTIALS)
        password_decrypted = password_info.get(wa.WA_PASSWORD_DECRYPTION_STATUS,"")
        # パスワードが復号済みならば
        if password_decrypted == wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED:
            for param in param_list:
                result_val[param] = password_info.get(param,"")
                # 秘密鍵取得の場合
                if wa.SYSTEM_NETWORK_PRIVATEKEY_CRED == param:
                    result_val[param] = read_key_file(SAV_ENC_PRIKEY_PATH)
        else:
            # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
            with self.get_locked_cur() as cur:
                sql = "select key, value from properties where key in (" \
                    + ",".join(str(key).__repr__() for key in param_list) + ");"
                # sqlに記述したSQLコマンドを実行する.
                for key, val in cur.execute(sql).fetchall():
                    result_val[key] = val

        response = self.make_response(msg)
        response["result"]["data"] = result_val

        return response

    ## Propertyの排他状態を取得.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return 送信元スレッドへの応答メッセージ..
    def get_status(self, msg):
        # 取得するPropertyのリスト
        param_list = msg["param"]
        result_val = {};

        # 取得するパスワードのリスト
        for key in param_list:
            if key in self.notify_status_param:
                result_val[key] = "Unlocked" if self.is_generate_privatekey else "Locked"

        response = self.make_response(msg)
        response["result"]["data"] = result_val

        return response

    ## Propertyの排他状態を設定.
    #  @param self オブジェクトポインタ.
    #  @param status 設定するプロパティステータス.
    #  @param prop 現在のプロパティ値.
    #  @param notify_status 通知するステータス.
    #  @param notify_param 通知するプロパティ値.
    #  @return 送信元スレッドへの応答メッセージ..
    def __set_privatekey_status(self, status, prop, notify_status, notify_param):

        # 現在と設定値が変わっている場合のみ通知.
        if self.is_generate_privatekey != status:
            # 排他状態を設定
            self.is_generate_privatekey = status

            for stakey in self.notify_status_param:
                notify_status[stakey] = "Unlocked" if self.is_generate_privatekey else "Locked"

            pub_status = "Created" if os.path.exists(SAV_ENC_PUBKEY_PATH) else "Cleared"
            notify_param[wa.SYSTEM_NETWORK_PUBLICKEY_STATUS_CRED] = pub_status

            # 排他解除された場合は値再生成
            if self.is_generate_privatekey:
                self.__regenerated_enc_aurhinfo(prop, notify_param)
            # 排他された場合は現在値通知
            else:
                for stakey in self.notify_status_param:
                    for paramkey in self.notify_param_dec_conv_map:
                        if stakey in paramkey and paramkey in prop:
                            notify_param[paramkey] = prop[paramkey]



    ## 転送先設定のパスワード値取得.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return 送信元スレッドへの応答メッセージ..
    def get_upload_credential(self, msg):
        result = {}
        suffix_split_re = re.compile("#")

        # 揮発領域からパスワード設定値を取得
        prop = read_json_file(SECURITY_CREDENTIALS)

        # 取得するパスワードのリスト
        for key in self.ftp_upload_settings_param:
            if key not in self.notify_param_enc_conv_map:
                continue
            if self.notify_param_enc_conv_map[key] not in prop:
                continue

            _, suffix, paramkey = suffix_split_re.split(self.notify_param_enc_conv_map[key])
            param = {};
            param[paramkey] = prop[self.notify_param_enc_conv_map[key]]

            if suffix in result:
                result[suffix][paramkey] = param[paramkey]
            else:
                result[suffix]= param

        response = self.make_response(msg)
        response["result"]["data"] = result

        return response

    ## 鍵ファイルのDB登録処理
    #  @param self オブジェクトポインタ.
    #  @param pub_status 公開鍵の生成状態.
    def __set_property_key_info(self, pub_status):
        # 内部データベースに鍵情報を設定する.
        db_param = {}
        db_param[wa.SYSTEM_NETWORK_PUBLICKEY_STATUS_CRED] = pub_status
        if "Created" == pub_status:
            # 生成済み状態の場合は設定.
            db_param[wa.SYSTEM_NETWORK_PUBLICKEY_CRED] = read_key_file(SAV_ENC_PUBKEY_PATH)
        else:
            # 未生成の場合は空文字.
            db_param[wa.SYSTEM_NETWORK_PUBLICKEY_CRED] = ""

        self._set_properties(db_param)

    ## 暗号化情報更新処理
    #  @param self オブジェクトポインタ.
    #  @param prop 現在のプロパティ値.
    #  @param notify_param 通知するプロパティ値.
    def __regenerated_enc_aurhinfo(self, prop, notify_param):
        comkey = read_key_file(SAV_ENC_COMKEY_PATH)
        if not comkey:
            wa.ep("__regenerated_enc_aurhinfo failed")
            return

        # SSIDを取得.
        for key in self.target_neta_set_param:
            if wa.SECURITY_CREDENTIAL_PREFSSID_VALUE == key:
                continue
            sql = "select key, value from properties where key = ?;"
            db = self.get_db()
            data = db.execute(sql,(key,)).fetchall()[0]
            _, val = data 
            # SSIDが揮発と異なる値だったら合わせて更新.
            if ((key not in prop)
                or ( val != prop[key])):
                prop[key] = val

        # 揮発領域の値を暗号化
        for key in self.notify_param_enc_conv_map:
            # 揮発領域に未設定の場合はスキップ
            if key not in prop:
                continue

            encparam = self.__encrypt_aes_128(prop[key], comkey[:32], comkey[32:64])
            if not encparam:
                continue

            prop[self.notify_param_enc_conv_map[key]] = encparam
            notify_param[self.notify_param_enc_conv_map[key]] = encparam

    ## AES128での暗号化処理.
    #  @param self オブジェクトポインタ.
    #  @param param 暗号化する値.
    #  @param key 暗号化に使用するkey.
    #  @param iv  暗号化に使用するiv.
    #  @return 成功時 暗号化した値, 失敗時 空文字.
    def __encrypt_aes_128(self, param, key, iv):
        encparam = ""
        try:
            # salt付与
            tmpparam = param + SAV_ENC_SALT
            with open(SAV_ENC_TMP_PATH, "w") as f:
                 f.write(tmpparam)
            command = ["openssl", "aes-128-cbc", "-e", "-in", SAV_ENC_TMP_PATH, "-iv", iv, "-K", key, "-base64"]
            p = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
            encparam = p.stdout.read().rstrip('\n')
            os.remove(SAV_ENC_TMP_PATH)
        except Exception as e:
            wa.ep("__encrypt_aes_128 failed:" + str(e))

        return encparam

    ## AES128での復号化処理.
    #  @param self オブジェクトポインタ.
    #  @param encparam 復号化する値.
    #  @param key 復号化に使用するkey.
    #  @param iv  復号化に使用するiv.
    #  @return 成功時 True, 失敗時 False.
    #  @return 成功時 復号化した値, 失敗時 空文字.
    def __decrypt_aes_128(self, encparam, key, iv):
        is_dec = False
        decparam = ""
        try:
            with open(SAV_DEC_TMP_PATH, "wb") as f:
                 f.write(base64.b64decode(encparam))
            command = ["openssl", "aes-128-cbc", "-d", "-in", SAV_DEC_TMP_PATH, "-iv", iv, "-K", key]
            p = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
            tmpparam = p.stdout.read().rstrip('\n')
            os.remove(SAV_DEC_TMP_PATH)

            # saltチェックと取り外し.
            if tmpparam[-4:] == SAV_ENC_SALT:
                is_dec = True
                decparam = tmpparam[:-4]

        except Exception as e:
            wa.ep("__decrypt_aes_128 failed:" + str(e))

        return is_dec, decparam

# ---------------------------------------------------------------------------
# P.Process.Execute

    ## 暗号化対象のパスワードのNotify通知要求.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return なし.
    def request_password_notification(self, msg):
        funcname_savona = "P.Process.Execute"
        funcname = "request_password_notification"
        error = False
        error_code = INTERNAL_ERROR
        error_message = funcname + " failed"
        try:
            prop_dic = {"temp": {"client_api": "clear_ccm_cert"}}
            self.init_proc_dict(prop_dic)
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg)
            proc_id = prop_dic["temp"]["process_id"]
            response["result"]["proc_id"] = proc_id
        except Exception as e:
            error = True
            wa.ep(str(e))
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg, True, "param or param.proc_id does not exist?")
        finally:
            # 送信元スレッドへレスポンスメッセージを送信する.
            self.send(response)

        if error:
            return

        # Savona server 経由で処理開始のnotifyを送信する.
        self._send_notify_process_started({funcname_savona: proc_id})

        # FTP設定のユーザ名/パスワードの通知用リスト
        notify_list = {}
        try:
            # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
            with self.get_locked_cur() as cur:
                # Upload SettingのServer Setting1~3の設定を取得
                sql = "select id, upload_setting_json from upload_settings where id >= 3 order by id ASC;"
                # sqlに記述したSQLコマンドを実行する.
                result = cur.execute(sql).fetchall()
                preset_num = 1;
                for record in result:
                    id = record[0]
                    upload_setting = json.loads(record[1])
                    username = upload_setting.get("ftp_user_name","")
                    password = upload_setting.get("ftp_password","")

                    notify_key = "Security.Credential#ftp_preset" + str(preset_num) + ".key"
                    notify_value = "Security.Credential#ftp_preset" + str(preset_num) + ".value"
                    notify_list[notify_key] = username
                    notify_list[notify_value] = password
                    preset_num += 1

                # ST設定のパスワード値(Security.Credential#prefssid.value)を取得
                sql = "select value from properties where key = ?;"
                # sqlに記述したSQLコマンドを実行する.
                prefssid_value = cur.execute(sql, (wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,)).fetchall()[0][0]
                notify_list[wa.SECURITY_CREDENTIAL_PREFSSID_VALUE] = prefssid_value

            # FTP設定,ST設定のユーザ名/パスワードを送信
            self._send_notify(notify_list)

        except Exception as e:
            wa.ep(str(e))
            error = True

        if error:
            # Savona server 経由でエラー終了のnotifyを送信する.
            self._send_notify_process_erroroccurred({
                "method": funcname_savona,
                "id": proc_id,
                "code": error_code,
                "message": error_message
            })
        else:
            # Savona server 経由で処理完了のnotifyを送信する.
            self._send_notify_process_completed({
                "method": funcname_savona,
                "id": proc_id,
                "result": funcname + " completed"
            })

    ## 暗号鍵生成処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return なし.
    def generate_enc_key(self, msg):
        funcname_savona = "P.Process.Execute"
        funcname = "generate_enc_key"
        error = False
        error_code = INTERNAL_ERROR
        error_message = funcname + " failed"
        try:
            param = msg["param"]
            proc_id = msg["param"]["proc_id"]

            # return success response anyway
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg)

            response["result"]["proc_id"] = proc_id
        except Exception as e:
            error = True
            wa.ep(str(e))
            traceback.print_exc()

            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg, True, "param or param.proc_id does not exist?")
        finally:
            # 送信元スレッドへレスポンスメッセージを送信する.
            self.send(response)

        if error:
            return

        # Savona server 経由で処理開始のnotifyを送信する.
        self._send_notify_process_started({funcname_savona: proc_id})

        try:
            if "credential" in param["key"]:
                # すでに生成中の場合は強制停止
                if (self.gen_pri_process) and (None == self.gen_pri_process.poll()) :
                    os.killpg(os.getpgid(self.gen_pri_process.pid), signal.SIGTERM)

                # スレッドが残っている場合は処理終了まで待機
                if (self.generate_enc_key_th) and (self.generate_enc_key_th.is_alive()) :
                    self.generate_enc_key_th.join()

                # 秘密鍵生成スレッド生成
                self.gen_proc_id = proc_id
                self.generate_enc_key_th = threading.Thread(target=self.__act_generate_enc_key)
                self.generate_enc_key_th.start()
            else:
                # Savona server 経由でエラー終了のnotifyを送信する.
                self._send_notify_process_erroroccurred({
                    "method": funcname_savona,
                    "id": proc_id,
                    "code": error_code,
                    "message": error_message
                })
        except Exception as e:
            wa.ep(str(e))
            # Savona server 経由でエラー終了のnotifyを送信する.
            self._send_notify_process_erroroccurred({
                "method": funcname_savona,
                "id": proc_id,
                "code": error_code,
                "message": error_message
            })

    ## 秘密鍵生成処理.
    #  @param self オブジェクトポインタ.
    #  @param param 受信したパラメータ.
    #  @return 実行結果.
    def __act_generate_enc_key(self):
        funcname_savona = "P.Process.Execute"
        funcname = "generate_enc_key"
        error = True
        error_code = INTERNAL_ERROR
        error_message = funcname + " failed"
        try:
            self.__delete_key_file()
            notify_param = {}
            notify_status = {}
            prop = read_json_file(SECURITY_CREDENTIALS)
            # 秘密鍵をクリア状態に設定して通知.
            self.__set_privatekey_status(False, prop, notify_status, notify_param)
            if notify_status:
                self.__send_notify_status(notify_status)
            if notify_param:
                self._send_notify(notify_param)

            # 秘密鍵を生成.
            pri_command = ["openssl", "genrsa", "-rand", "/dev/urandom", "-out", SAV_ENC_PRIKEY_PATH]
            self.gen_pri_process = subprocess.Popen(pri_command, stdout=subprocess.PIPE, preexec_fn=os.setsid)
            self.gen_pri_process.wait()

            # 秘密鍵が正常に生成できた場合.
            if (0 == self.gen_pri_process.returncode) and (os.path.exists(SAV_ENC_PRIKEY_PATH)):
                wa.ep("generate public key")
                # 公開鍵と共通鍵を生成.
                self.__act_generate_pub_and_com_key()

                # 認証情報ファイルの書き込み排他のmutex取得(現在は500msで処理完了するが、余裕をもってTimeout2secで設定)
                self.passwdfile_mutex.acquire(True,2)

                # 揮発の値を再度取得
                prop = {}
                prop = read_json_file(SECURITY_CREDENTIALS)

                # 秘密鍵を生成状態に設定し、認証情報暗号化.
                notify_param.clear()
                notify_status.clear()
                self.__set_privatekey_status(True, prop, notify_status, notify_param)

                # 更新された値を揮発保存.
                write_json_file(SECURITY_CREDENTIALS,prop)

                # 認証情報ファイルの書き込み排他のmutex解放
                self.passwdfile_mutex.release()

                # 内部データベースに鍵情報を設定する.
                pub_status = "Created" if os.path.exists(SAV_ENC_PUBKEY_PATH) else "Cleared"
                self.__set_property_key_info(pub_status)

                # Notify通知するパラメータ
                notify_param[wa.SYSTEM_NETWORK_PRIVATEKEY_CRED] = read_key_file(SAV_ENC_PRIKEY_PATH)

                # 更新したパスワード情報を通知
                if notify_param:
                    self.__send_notify_status(notify_status)
                    self._send_notify(notify_param)

                error = False
        except Exception as e:
                wa.ep("process failed:" + str(e))

        if error:
            # Savona server 経由でエラー終了のnotifyを送信する.
            self._send_notify_process_erroroccurred({
                "method": funcname_savona,
                "id": self.gen_proc_id,
                "code": error_code,
                "message": error_message
            })
        else:
            # Savona server 経由で処理完了のnotifyを送信する.
            self._send_notify_process_completed({
                "method": funcname_savona,
                "id": self.gen_proc_id,
                "result": funcname + " completed"
            })

    ## 公開鍵と共通鍵生成処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __act_generate_pub_and_com_key(self):
        # 公開鍵を生成.
        pub_command = ["openssl", "rsa", "-in", SAV_ENC_PRIKEY_PATH, "-pubout", "-out", SAV_ENC_PUBKEY_PATH]
        p = subprocess.Popen(pub_command, stdout=subprocess.PIPE)
        p.wait()

        # 共通鍵を生成.
        subprocess.call("cat /dev/urandom | base64 | head -c 32 | xxd -p -c 32 > " + SAV_ENC_COMKEY_PATH, shell=True)

    ## 鍵削除処理.
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def __delete_key_file(self):
        if os.path.exists(SAV_ENC_PRIKEY_PATH):
            os.remove(SAV_ENC_PRIKEY_PATH)
        if os.path.exists(SAV_ENC_PUBKEY_PATH):
            os.remove(SAV_ENC_PUBKEY_PATH)
        if os.path.exists(SAV_ENC_COMKEY_PATH):
            os.remove(SAV_ENC_COMKEY_PATH)


    ## Savona通信暗号化鍵交換処理.
    #  @param self オブジェクトポインタ.
    #  @param msg 受信したメッセージ.
    #  @return なし.
    def get_savona_enc_key(self, msg):
        funcname_savona = "P.Process.Execute"
        funcname = "get_savona_enc_key"
        error = False
        error_code = INTERNAL_ERROR
        error_message = funcname + " failed"
        try:
            param = msg["param"]
            proc_id = msg["param"]["proc_id"]

            # return success response anyway
            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg)

            response["result"]["proc_id"] = proc_id
        except Exception as e:
            error = True
            wa.ep(str(e))
            traceback.print_exc()

            # 送信元スレッドへの応答メッセージを生成する.
            response = self.make_response(msg, True, "param or param.proc_id does not exist?")
        finally:
            # 送信元スレッドへレスポンスメッセージを送信する.
            self.send(response)

        if error:
            return

        # Savona server 経由で処理開始のnotifyを送信する.
        self._send_notify_process_started({funcname_savona: proc_id})

        result = {}
        error = self.__act_get_savona_enc_key(param, result)

        if error:
            # Savona server 経由でエラー終了のnotifyを送信する.
            self._send_notify_process_erroroccurred({
                "method": funcname_savona,
                "id": proc_id,
                "code": error_code,
                "message": error_message
            })
        else:
            # Savona server側で判断できるよう実行methodを追加
            result["process_method"] = funcname;
            # Savona server 経由で処理完了のnotifyを送信する.
            self._send_notify_process_completed({
                "method": funcname_savona,
                "id": proc_id,
                "result": result
            })

    ## 一時鍵取得と共通鍵の暗号化処理.
    #  @param self オブジェクトポインタ.
    #  @param param 受信したパラメータ.
    #  @param result 返送するパラメータ.
    #  @return 実行結果.
    def __act_get_savona_enc_key(self, param, result):
        error = True
        try:
            # key,ivを復号.
            tmpkey = self.__decrypt_rsa_sav_tmp_key(param["tmpkey"])
            if not tmpkey:
                wa.ep("decrypt tmpkey failed")
                return error

            tmpiv = self.__decrypt_rsa_sav_tmp_key(param["tmpiv"])
            if not tmpiv:
                wa.ep("decrypt tmpiv failed")
                return error

            # 一時鍵で共通鍵を暗号化.
            comkey = read_key_file(SAV_ENC_COMKEY_PATH)
            if not comkey:
                wa.ep("__act_get_savona_enc_key failed")
                return

            result["commonkey"] = self.__encrypt_aes_128(comkey[:32], tmpkey, tmpiv)
            if not result["commonkey"]:
                wa.ep("encrypt commonkey failed")
                return error

            result["commoniv"] = self.__encrypt_aes_128(comkey[32:64], tmpkey, tmpiv)
            if not result["commoniv"]:
                wa.ep("decrypt commoniv failed")
                return error

            error = False
        except Exception as e:
                wa.ep("process failed:" + str(e))

        return error

    ## 一時鍵復号処理.
    #  @param self オブジェクトポインタ.
    #  @param encparam 暗号化された一時鍵.
    #  @return 復号した一時鍵.
    def __decrypt_rsa_sav_tmp_key(self, encparam):
        decparam = ""
        # keyを復号.
        with open(SAV_DEC_TMP_PATH, "wb") as f:
             f.write(base64.b64decode(encparam))
        dec_command = ["openssl", "rsautl", "-inkey", SAV_ENC_PRIKEY_PATH, "-in", SAV_DEC_TMP_PATH, "-decrypt"]
        p = subprocess.Popen(dec_command, stdout=subprocess.PIPE, text=True)
        tmpparam = p.stdout.read().rstrip('\n')
        os.remove(SAV_DEC_TMP_PATH)

        # saltチェックと取り外し.
        if tmpparam[-4:] == SAV_ENC_SALT:
            decparam = tmpparam[:-4]

        return decparam

# ---------------------------------------------------------------------------
# Notify

    ## SVNSへの通知処理
    #  @param self オブジェクトポインタ.
    #  @param prop 通知するパラメータのリスト.
    #  @return なし.
    def _send_notify(self, prop):
        propname_suffix_split_re = re.compile("#|$")

        # SSIDがない場合はDBから取り出したものを使用
        if (wa.SECURITY_CREDENTIAL_PREFSSID_VALUE in prop) and (wa.SECURITY_CREDENTIAL_PREFSSID_KEY not in prop):
            sql = "select key, value from properties where key = ?;"
            db = self.get_db()
            data = db.execute(sql,(wa.SECURITY_CREDENTIAL_PREFSSID_KEY,)).fetchall()[0]
            key, val = data 
            prop[key] = val

        if ( (wa.SECURITY_CREDENTIAL_WA_KEY in prop) or (wa.SECURITY_CREDENTIAL_CAM_KEY in prop) ):
            prop[wa.SECURITY_CREDENTIAL_LATESTUPDATED_WA] = datetime.datetime.now().strftime("%Y-%m-%d_%H:%M:%S")

        param = {}
        for key, value in prop.items():
            keytype = self.notify_param_type.get(key,"")
            # keytypeが空の場合
            if not keytype:
                wa.ep("can't find [" + key + "] type")
                continue

            try:
                list_tmp = propname_suffix_split_re.split(key)
                propname = list_tmp[0]
                suffix   = list_tmp[1]
                # {propname:{suffix:{key:value}}}の場合.
                if 3 == len(list_tmp) - 1:
                    tmpparam = {}
                    tmpkey = list_tmp[2]
                    self.__make_notify_param(tmpparam, keytype, suffix, tmpkey, value)
                    if propname in param:
                        if suffix in param[propname]:
                            param[propname][suffix][tmpkey] = tmpparam[suffix][tmpkey]
                        else:
                            param[propname][suffix] = tmpparam[suffix]
                    else:
                        param[propname] = tmpparam
                    continue
            except Exception as e:
                propname = key
                suffix = ""

            # Notifyするパラメータを成形.
            self.__make_notify_param(param, keytype, propname, suffix, value)
                
        msg = {
            "msgid": self.get_msgid(),
            "method": "SVNS.notify.property.value.changed",
            "param": param,
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": "SVNS"
        }

        # メッセージを送信する.
        self.send(msg)

    ## SVNSへの通知する値の生成.
    #  @param self オブジェクトポインタ.
    #  @param param 通知するパラメータのリスト.
    #  @param keytype 通知するパラメータのデータ型.
    #  @param propname 通知するパラメータのプロパティ名.
    #  @param suffix 通知するパラメータの識別子.
    #  @param value 通知するパラメータの値.
    #  @return なし.
    def __make_notify_param(self, param, keytype, propname, suffix, value):
        suffix_map_split_re = re.compile("\\.|$")
        suffix_arr_split_re = re.compile("-|$")
        if keytype == "string":
            param[propname] = value
        elif keytype in ["int", "int64"]:
            try:
                value = int(value)
            except Exception:
                wa.ep("cannot convert value " + value + " to int")
                value = 0
            param[propname] = value
        elif keytype == "bool":
            try:
                value = bool(int(value))
            except Exception:
                wa.ep("cannot convert value " + value + " to int")
                value = False
            param[propname] = value
        elif keytype in ["array", "arrayint", "arrayint64"]:
            if not param.get(propname): param[propname] = []

            if keytype in ["arrayint", "arrayint64"]:
                try:
                    value = int(value)
                except Exception:
                    wa.ep("cannot convert value " + value + " to int")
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
                    wa.ep("cannot convert value " + value + " to int")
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
                    # wa.ep(param[propname][id])
            elif kv == "value": # mapv
                if len(param[propname][id]) == 0:
                    param[propname][id] = {"temp": value}
                else:
                    kvkey = list(param[propname][id].items())[0][0]
                    param[propname][id][kvkey] = value

        elif keytype in ["mapint", "mapint64", "mapfloat", "mapbool", "mapbin", "map"]:
            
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
            wa.ep("invalid type " + keytype)

    ## SVNSへの排他通知処理
    #  @param self オブジェクトポインタ.
    #  @param param 通知するパラメータのリスト.
    #  @return なし.
    def __send_notify_status(self, param):

        msg = {
            "msgid": self.get_msgid(),
            "method": "SVNS.notify.property.status.changed",
            "param": param,
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": "SVNS"
        }

        # メッセージを送信する.
        self.send(msg)

    ## set_propertiesの実行要求送信
    #  @param self オブジェクトポインタ.
    #  @param to 送信先プロセス名.
    #  @param param 送信パラメータ.
    #  @return なし.
    def _send_set_properties(self, to, param):
        msg = {
            "msgid": self.get_msgid(),
            "method": to + ".set_properties",
            "param": param,
            "error": "NULL",
            "result": "NULL",
            "from": self.prefix,
            "to": to
        }

        # メッセージを送信する.
        self.send(msg)

    ## 転送先設定(FTP)の更新
    #  @param self オブジェクトポインタ.
    #  @param key 更新対象のキー名.
    #  @param key 更新対象のキーの値.
    #  @return なし.
    def _update_ftp_upload_setting(self, key, value):
        target_id = 0
        target_option_key = ""
        # 更新するupload_settingsのidを特定
        if key == wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE:
            target_id = 3
        elif key == wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE:
            target_id = 4
        elif key == wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE:
            target_id = 5

        # 更新するupload_settingsのoptionのキーを特定
        if key == wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY:
            target_option_key = "ftp_user_name"
        elif key == wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE \
              or key == wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE:
            target_option_key = "ftp_password"

        # 期待外の設定値の場合、処理を終了
        if target_id == 0 or target_option_key =="":
            return

        get_upload_setting_sql = "select upload_setting_json from upload_settings where id = ?;"
        update_upload_setting_sql = "update upload_settings set upload_setting_json = ? where id = ?;"
        
        # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
        with self.get_locked_cur() as cur:
            # sqlに記述したSQLコマンドを実行し、転送設定を取得する.
            ftp_setting = cur.execute(get_upload_setting_sql, (target_id,)).fetchall()[0][0]
            # 取得した転送設定をJSONのデータからpythonのオブジェクト(辞書型)に変換する.
            ftp_setting = json.loads(ftp_setting)
            # 指定のキー値を更新
            ftp_setting[target_option_key] = value
            # sqlに記述したSQLコマンドを実行し、転送設定を更新する.
            cur.execute(update_upload_setting_sql, (json.dumps(ftp_setting), target_id))

    ## 転送先設定(NCM)の更新
    #  @param self オブジェクトポインタ.
    #  @param key 更新対象のキー名.
    #  @param key 更新対象のキーの値.
    #  @return なし.
    def _update_ncm_upload_setting(self, key, value):
        target_option_key = ""

        # 更新する「wa.default_server_setting_ccm0」のoptionのキーを特定
        if key == wa.SECURITY_CREDENTIAL_CCM_UPLOAD_KEY:
            target_option_key = "ftp_user_name"
        elif key == wa.SECURITY_CREDENTIAL_CCM_UPLOAD_VALUE:
            target_option_key = "ftp_password"

        # 期待外の設定値の場合、処理を終了
        if target_option_key =="":
            return

        get_upload_setting_sql = "select value from properties where key = ?;"
        update_upload_setting_sql = "update properties set value = ? where key = ?;"

        # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
        with self.get_locked_cur() as cur:
            # sqlに記述したSQLコマンドを実行し、転送設定を取得する.
            result = cur.execute(get_upload_setting_sql, (wa.WA_DEFAULT_SERVER_SETTING_CCM,)).fetchall()[0][0]
            # 転送先設定(NCM)が空じゃなければユーザ名/パスワードを更新
            if result != "":
                # 取得した転送設定をJSONのデータからpythonのオブジェクト(辞書型)に変換する.
                ncm_upload_setting = json.loads(result)
                # 指定のキー値を更新
                ncm_upload_setting["option"][target_option_key] = value
                # sqlに記述したSQLコマンドを実行し、転送設定を更新する.
                cur.execute(update_upload_setting_sql, (json.dumps(ncm_upload_setting), wa.WA_DEFAULT_SERVER_SETTING_CCM))

    ## 全暗号化対象のパスワードの復号状態確認
    #  @param self オブジェクトポインタ.
    #  @return True:全パスワード復号済み, False:全パスワードが復号済みでない.
    def _check_all_password_is_already_decrypt(self):
        check_target_key = [
            wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET1_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET2_VALUE,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_KEY,
            wa.SECURITY_CREDENTIAL_FTP_PRESET3_VALUE,
        ]

        password_info = read_json_file(SECURITY_CREDENTIALS)

        # 全パスワードがsecurity_credentials.json内にあるか確認
        # 
        for key in check_target_key:
            if key not in password_info:
                return False
                
        return True

    ## DBの特定パスワード情報を空設定する
    #  @param self オブジェクトポインタ.
    #  @return なし.
    def _clear_all_password_from_db(self):
        clear_properties_key = [
            wa.SECURITY_CREDENTIAL_WA_KEY,
            wa.SECURITY_CREDENTIAL_WA_VALUE,
            wa.SECURITY_CREDENTIAL_CAM_KEY,
            wa.SECURITY_CREDENTIAL_CAM_VALUE,
            wa.SECURITY_CREDENTIAL_PREFSSID_VALUE,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_KEY,
            wa.SECURITY_CREDENTIAL_CCM_CURRENT_VALUE,
        ]

        # スレッドごとのsqlite3インスタンスを取得しデータベースをロックする.
        with self.get_locked_cur() as cur:
            # Propertiesテーブル内のパスワード情報を空設定する
            sql = "update properties set value = \"\" where key in (" \
                + ",".join(str(key).__repr__() for key in clear_properties_key) + ");"
            cur.execute(sql)

            # upload_settingsテーブル内のServer Setting1~3のupload_settings_jsonを取得
            sql = "select id, upload_setting_json from upload_settings where id >= 3;"
            result = cur.execute(sql).fetchall();

            id_index = 0
            upload_settings_json_index = 1
            # Server Setting1~3のupload_settings_json内のユーザ名/パスワードを空設定
            for record in result:
                upload_setting_info = json.loads(record[upload_settings_json_index])
                upload_setting_info["ftp_user_name"] = ""
                upload_setting_info["ftp_password"] = ""

                valarr = []
                valarr.append(json.dumps(upload_setting_info))
                valarr.append(record[id_index])
                # 該当IDのupload_settings_jsonを更新
                sql = "update upload_settings set upload_setting_json = ? where id = ?;"
                cur.execute(sql,tuple(valarr));

            # 転送Job内からCCM転送設定を対象に空設定
            sql = "update transfer_jobs set transfer_setting_json = \"\" \
                    where setting_id = 2 and length(transfer_setting_json) < 4;"
            cur.execute(sql);

# ----

if __name__ == "__main__":
    args = sys.argv
    # 引数が１つのみあるの場合
    if len(args) == 2:
        if args[1] == "check_decrypted":
            ret = check_decrypted_form_sh()
            if ret == wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED:
                print(wa.WA_PASSWORD_DECRYPTION_STATUS_DECRYPTED)
            else:
                print(wa.WA_PASSWORD_DECRYPTION_STATUS_UNDECRYPTED)
    # 引数が2つのみあるの場合
    elif len(args) == 3:
        if args[1] == "get_properties":
            # 指定されたKeyのパスワード値を取得し、Printで応答
            get_properties_form_sh(args[2])
    else:
        wa.start_client(password_encrypt_ctrl())
