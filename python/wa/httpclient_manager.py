#!/usr/bin/env python
# -*- coding: utf-8 -*-

import wa

import json
import queue
import threading
import time
import traceback

import wa.httpclient.httprequest.common as common

# ----
CS_SERVER_PRODUCTION_URL = "https://cs.d-imaging.sony.co.jp/PpUndLyQbU/PpUndLyQbU"
CS_SERVER_DEVELOPMENT_URL = "https://kanga.ps-depot-developer.com/FSErFHP8Je0xINMFVv9P/api/firmwarelist_api.php"
SERVER_URL_LIST = {
    0: CS_SERVER_PRODUCTION_URL,
    1: CS_SERVER_DEVELOPMENT_URL,
}

SESSION_LOCALE = "pmm"
SESSION_LANGUAGE = "en_US"
POST_CONTENT_TYPE = "application/json"

UINT16_MAX = 65535
CONNECT_TIMEOUT_SEC = 180
RETRY_DELAY_SEC = 120

ERR_REQ_PARAM = 1010
ERR_ACCESS_TYPE = 1011
ERR_JSON_PARSE_OR_JSON_DECIMAL = 1101

NOT_RETRY_ERROR_CODE = [
    common.CANCEL,
    common.ERR_CA_AUTH,
    common.ERR_UNKNOWN
]
RETRY_ERROR_CODE = [
    common.ERR_NETWORK_TRANSFER,
    common.ERR_CONNECT,
    common.ERR_CURLE_HTTP2,
    common.ERR_CURLE_SEND,
    common.ERR_CURLE_RECV
]
RESULT_PARAM = {
    common.SUCCESS:                 "Server access success",
    common.CANCEL:                  "Server access canceled",
    common.ERR_NETWORK_TRANSFER:    "Server access network transfer error",
    common.ERR_CONNECT:             "Server access connection error",
    common.ERR_CA_AUTH:             "Server access certification error",
    common.ERR_CURLE_HTTP2:         "Server access HTTP2 error",
    common.ERR_CURLE_SEND:          "Server access send error",
    common.ERR_CURLE_RECV:          "Server access recv error",
    common.ERR_UNKNOWN:             "Server access other error",
    ERR_REQ_PARAM:                  "Request parameter error",
    ERR_ACCESS_TYPE:                "Access url type error",
    ERR_JSON_PARSE_OR_JSON_DECIMAL: "JSON parse or JSON decimal error",
}

# ----

# HttpClientのDataReceiverを継承した、HttpClientのCallback受信用クラス
class response_receiver(wa.DataReceiver):
    def __init__(self):
        wa.lp("response_receiver initialized")
        self.result_data = None
        self.result_headers = []

    def __del__(self):
        wa.lp("response_receiver finalized")

    # bytes型のJSONデータ受信処理(DataReceiverのメソッドをオーバーライド)
    def receive_data(self, data):
        wa.lp("received JSON data from httpclient callback")
        self.result_data = data

    # bytes型のHeaderデータ受信処理(DataReceiverのメソッドをオーバーライド)
    def receive_headers(self, head_item):
        wa.lp("received header data from httpclient callback")
        self.result_headers.append(head_item)

    # JSONデータの取得処理
    def get_result_data_and_headers(self):
        return self.result_data, self.result_headers

# HttpClientを利用してCSサーバー接続要求を行う、HttpClientManagerクラス
class httpclient_manager(wa.client):

    def __init__(self):
        wa.client.__init__(self, "HTCM")
        self.post_req_builder = None
        self.stop_thread_status = False
        self.target_url = ""
        self.post_data = None
        self.header_data = None
        self.is_error = False
        self.is_retry = False
        self.is_cancel = False
        self.result_code = 0
        self.result_data = None
        self.latest_major_version = ""
        self.latest_minor_version = ""
        self.method = ""
        self.proc_id = 0
        self.req_model_name = ""

    def terminate(self, _):
        self.set_terminate()

    # CSサーバー接続要求処理
    def req_cs_server_access(self, msg):
        wa.lp("req_cs_server_access start")
        try:
            self.method = "req_cs_server_access"
            self.proc_id = msg["param"]["proc_id"]
            response = self.make_response(msg)
            response["result"]["proc_id"] = self.proc_id
        except Exception as e:
            wa.ep(str(e))
            traceback.print_exc()
            response = self.make_response(msg, True, "param or param.proc_id does not exist?")
            return
        finally:
            self.send(response)

        self.request_queue = queue.Queue()
        self.thread = threading.Thread(target = self._httpclient_connection_thread)
        self.thread.start()
        self._update_queue(msg)

    # HttpClientの接続用Thread
    def _httpclient_connection_thread(self):
        wa.lp("httpclient_connection_thread start")
        self.stop_thread_status = False
        result_data = None
        result_headers = []
        while True :
            if self.stop_thread_status:
                break

            msg = self.request_queue.get()
            if not msg : # 無効なメッセージだったら
                continue

            wa.lp("Get msg from request_queue:" + str(msg))
            self._send_notify_process_started({self.method:self.proc_id})
            # 接続要求パラメータ作成
            self._create_cs_server_access_params(msg["param"])
            if self.is_error:
                response_msg = {
                    "method": "HTCM.resp_req_cs_server_access_result",
                    "msgid": self.get_msgid(),
                    "from": "HTCM",
                    "to": "HTCM",
                    "result": "NULL",
                    "error": "NULL",
                }
                self.send(response_msg)
                continue

            httpclient_callback = response_receiver()
            with wa.PostRequestBuilder() as builder:
                self.post_req_builder = builder
                self.post_req_builder.set_url(self.target_url)
                self.post_req_builder.set_response_callback(httpclient_callback)
                self.post_req_builder.post_raw_data(self.post_data)
                self.post_req_builder.set_request_headers(self.header_data)
                self.post_req_builder.set_connect_timeout(int(CONNECT_TIMEOUT_SEC))
                ret = self.post_req_builder.execute()
                self.post_req_builder = None

            result_data, result_headers = httpclient_callback.get_result_data_and_headers()
            for header in result_headers:
                wa.lp("CS Server access result headers:" + str(header))
            wa.lp("CS Server access result code:" + str(ret) + ", message:" + RESULT_PARAM[ret])
            del httpclient_callback

            if ret in NOT_RETRY_ERROR_CODE:
                self.is_error = True
                self._send_custom_notify_process_erroroccurred({
                    "method": self.method,
                    "id": self.proc_id,
                    "code": str(ret),
                    "message": RESULT_PARAM[ret],
                })
            elif ret in RETRY_ERROR_CODE:
                self.is_error = True
                self._send_custom_notify_process_erroroccurred({
                    "method": self.method,
                    "id": self.proc_id,
                    "code": str(ret),
                    "message": RESULT_PARAM[ret],
                })
                if not self.is_retry :
                    wa.lp("delay time 120sec started")
                    time.sleep(int(RETRY_DELAY_SEC))
                    wa.lp("delay time 120sec finished")
                    self.is_error = False
                    self.is_retry = True
                    self._update_queue(msg)
                    continue

            self.result_code = ret
            self.result_data = result_data

            response_msg = {
                "method": "HTCM.resp_req_cs_server_access_result",
                "msgid": self.get_msgid(),
                "from": "HTCM",
                "to": "HTCM",
                "result": "NULL",
                "error": "NULL",
            }
            self.send(response_msg)

        wa.lp("httpclient_connection_thread end")

    # Queueへのメッセージ追加処理
    def _update_queue(self, msg) :
        wa.lp("update_queue start")
        if not msg : # 無効なメッセージだったら
            self.request_queue.put(msg)
            self.thread.join()
            return
        self.request_queue.put(msg)

    # CSサーバー接続パラメータ作成処理
    def _create_cs_server_access_params(self, param):
        wa.lp("create_cs_server_access_params start")
        if not "model_name" in param or not param["model_name"]:
            wa.ep(RESULT_PARAM[ERR_REQ_PARAM])
            self.is_error = True
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_REQ_PARAM),
                "message": RESULT_PARAM[ERR_REQ_PARAM],
            })
            return
        self.req_model_name = param["model_name"]

        if not "current_version" in param or not param["current_version"]:
            wa.ep(RESULT_PARAM[ERR_REQ_PARAM])
            self.is_error = True
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_REQ_PARAM),
                "message": RESULT_PARAM[ERR_REQ_PARAM],
            })
            return

        self.post_data = json.dumps({
            "locale": SESSION_LOCALE,
            "language": SESSION_LANGUAGE,
            "ModelList": [{
                "modelName": param["model_name"],
                "currentVersion": param["current_version"]
            }]
        })

        if not "access_type" in param:
            wa.ep(RESULT_PARAM[ERR_ACCESS_TYPE])
            self.is_error = True
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_ACCESS_TYPE),
                "message": RESULT_PARAM[ERR_ACCESS_TYPE],
            })
            return

        try:
            access_type = int(float(param["access_type"]))
        except ValueError as e:
            wa.ep(str(e))
            wa.ep(RESULT_PARAM[ERR_ACCESS_TYPE])
            self.is_error = True
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_ACCESS_TYPE),
                "message": RESULT_PARAM[ERR_ACCESS_TYPE],
            })
            return

        if access_type in SERVER_URL_LIST:
            self.target_url = str(SERVER_URL_LIST[access_type])
        else:
            wa.ep(RESULT_PARAM[ERR_ACCESS_TYPE])
            self.is_error = True
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_ACCESS_TYPE),
                "message": RESULT_PARAM[ERR_ACCESS_TYPE],
            })
            return

        self.header_data = [
            "Content-Type:" + POST_CONTENT_TYPE,
        ]

    # CSサーバー接続要求結果返却処理
    def resp_req_cs_server_access_result(self, _):
        wa.lp("resp_req_cs_server_access_result start")
        self.stop_thread_status = True
        self.request_queue.put(None)
        self.thread.join()
        if self.is_error or self.is_cancel:
            wa.lp("error or cancel return")
            self._reset_flags()
            return

        self._get_firmware_version_from_json(self.result_data)

        if self.is_error:
            self._send_custom_notify_process_erroroccurred({
                "method": self.method,
                "id": self.proc_id,
                "code": str(ERR_JSON_PARSE_OR_JSON_DECIMAL),
                "message": RESULT_PARAM[ERR_JSON_PARSE_OR_JSON_DECIMAL],
            })
        else:
            self._send_notify_process_completed({
                "method": self.method,
                "id": self.proc_id,
                "result": {
                    "process_method": self.method,
                    "code": str(self.result_code),
                    "message": RESULT_PARAM[self.result_code],
                    "major_version": self.latest_major_version,
                    "minor_version": self.latest_minor_version
                }
            })
        self._reset_flags()

    # JSONデータのパース処理
    def _get_firmware_version_from_json(self, result_data):
        wa.lp("get_firmware_version_from_json start")

        if result_data == None:
            wa.ep("JSON data is None")
            self.is_error = True
            return

        if len(result_data) == 0:
            wa.ep("JSON data is empty")
            self.is_error = True
            return

        try:
            json_str = json.loads(result_data)
        except Exception as e:
            wa.ep(str(e))
            traceback.print_exc()
            self.is_error = True
            return

        if "firmwareList" not in json_str:
            wa.ep("not find firmwareList in json_str")
            self.is_error = True
            return

        firmware_list = json_str["firmwareList"]

        if not isinstance(firmware_list, list):
            wa.ep("not firmwareList is list. type is " + str(type(firmware_list)))
            self.is_error = True
            return

        for idx in range(len(firmware_list)):
            if "modelName" not in firmware_list[idx]:
                wa.ep("not find modelName in firmwareList")
                continue

            if not isinstance(firmware_list[idx]["modelName"], str):
                wa.ep("not modelName is str. type is " + str(type(firmware_list[idx]["modelName"])))
                continue

            model_name = firmware_list[idx]["modelName"]

            if model_name == self.req_model_name:
                if "firmwareVersion" not in firmware_list[idx]:
                    wa.ep("not find firmwareVersion in firmwareList")
                    self.is_error = True
                    return

                if not isinstance(firmware_list[idx]["firmwareVersion"], str):
                    wa.ep("not firmwareVersion is str. type is " + str(type(firmware_list[idx]["firmwareVersion"])))
                    self.is_error = True
                    return

                if firmware_list[idx]["firmwareVersion"] == "":
                    wa.ep("firmwareVersion is empty")
                    self.is_error = True
                    return

                firmware_version = firmware_list[idx]["firmwareVersion"]
                self._convert_fwversion_to_decimal(firmware_version)
                return

        wa.ep("not match req_model_name in firmwareList")
        self.is_error = True

    # FWバージョンの10進数変換処理
    def _convert_fwversion_to_decimal(self, firmware_version):
        wa.lp("convert_fwversion_to_decimal start")

        split_versions = firmware_version.split(".")
        if len(split_versions) != 2:
            wa.ep("latest version split error")
            self.is_error = True
            return

        try:
            major_version = int(split_versions[0])
            minor_version = int(split_versions[1])
        except ValueError as e:
            wa.ep(str(e))
            traceback.print_exc()
            self.is_error = True
            return

        if major_version > UINT16_MAX or minor_version > UINT16_MAX:
            wa.ep("major or minor_version is higher UINT16_MAX")
            self.is_error = True
            return

        self.latest_major_version = str(major_version)
        self.latest_minor_version = str(minor_version)

    # CSサーバー接続キャンセル処理
    def req_cs_server_access_cancel(self, _):
        wa.lp("req_cs_server_access_cancel start")
        if self.post_req_builder is not None:
            wa.lp("cancel requested")
            self.post_req_builder.cancel()
        self.is_cancel = True

    # Notify.Process.ErrorOccurred送信処理
    # clientの_send_notify_process_erroroccurred()はparam["code"]に5001が設定されてしまうため、
    # param["code"]にエラーコードを設定して送信する
    def _send_custom_notify_process_erroroccurred(self, param):
        msg = {
            "msgid" : self.get_msgid(),
            "to"    : "SVNS",
            "from"  : self.prefix,
            "method": "SVNS.notify.process.erroroccurred",
            "param" : param
            }
        self.send(msg)

    def _reset_flags(self):
        self.is_error = False
        self.is_retry = False
        self.is_cancel = False

if __name__ == "__main__":
    wa.start_client(httpclient_manager())