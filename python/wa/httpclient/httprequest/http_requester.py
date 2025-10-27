# -*- coding: utf-8 -*-

import pycurl
import os
from abc import ABC
from .utils import is_valid_http_url
from .common import *
from .create_client_factory import *
from .http_request_options import HttpRequestOptions
from wa.log import lp, ep

class HttpRequester:
    """ 
    @class 
        HttpRequester

    @brief 
        This class serves as the parent for CommonBuilder, encapsulating all functions.
    """

    def __init__(self):
        """ @brief 
            Constructor

        @param 
            None

        @return 
            None
        """
        self.__init_state()

    def __del__(self):
        self._close()

    def _close(self):
        self.__httpclient = None
        self.__request_options = None

    ## protected functions
    def _set_url(self, url:str):
        """
        @brief
            This is an protected API of HttpClient.
            Subclass will use it to set the URL to request resources from Web server.

        @param 
            url:str  Type of string. A legal HTTP(or HTTPS) url.

        @return 
            NO_ERROR
            PARAMETER_TYPE_ERROR
            PARAMETER_EMPTY_ERROR
            REQUEST_URL_ERROR
            UNSUPPORT_CLASS_TYPE_ERROR
        """
        if not isinstance(url, str):
            ep("Request url: " + str(url) + ", type error.")
            return ERROR_CODE.PARAMETER_TYPE_ERROR
        
        if len(url) == 0:
            ep("Request url is empty.")
            return ERROR_CODE.PARAMETER_EMPTY_ERROR

        if not is_valid_http_url(url):
            ep("Request url: " + str(url) + " is illegal.")
            return ERROR_CODE.REQUEST_URL_ERROR 

        from httpclient.get_request_builder import GetRequestBuilder
        from httpclient.post_request_builder import PostRequestBuilder

        if isinstance(self, GetRequestBuilder):
            lp("HTTPGET")
            self.__request_type = pycurl.HTTPGET
        elif isinstance(self, PostRequestBuilder):
            lp("HTTPPOST")
            self.__request_type = pycurl.HTTPPOST
        else:
            return ERROR_CODE.UNSUPPORT_CLASS_TYPE_ERROR

        # http/https assign        
        STR_CONLON = ":"
        http_type = url[0:url.index(STR_CONLON)]
        http_type_lower = str(http_type).lower()
        if "http" == http_type_lower:
            self.__request_options.is_https = False
        else:
            self.__request_options.is_https = True

        self.__request_options.request_url = url
        lp("Request url = " + str(self.__request_options.request_url))
        return ERROR_CODE.NO_ERROR
    
    def _set_post_raw_data(self, submit_data:bytes):
        """ @brief 
            This method is used to specify the data to be sent in the body of an HTTP POST request.
            The data is typically encoded into UTF-8 and sent to the server as bytes.

            Using the _set_post_raw_data method with the "POSTFIELDS" flag, 
            you can instruct HttpClient to send the specified data as the body of the request.

            You can send raw data such as JSON, XML, text, or files using the "POSTFIELDS" option, 
            so long as you set the appropriate MIME type in the HTTP headers for your POST data.

        @param     
            submit_data: A bytes array data to be POST.

        @return 
            NO_ERROR    
            PARAMETER_EMPTY_ERROR
            PARAMETER_TYPE_ERROR

        @note
            This is an internal API of HttpClient. If callers want to use it, 
            they must ensure that "submit_data" encoding into UTF-8.
        """
        if not isinstance(submit_data, bytes):
            return ERROR_CODE.PARAMETER_TYPE_ERROR
        
        if len(submit_data) > 0:
            self.__post_data = submit_data
            self.__post_data_type = pycurl.POSTFIELDS
            return ERROR_CODE.NO_ERROR
        else:
            return ERROR_CODE.PARAMETER_EMPTY_ERROR
            
    
    def _enable_certificate(self, enable:bool, cert_path:str):
        """
        @brief 
            _enable_certificate() method is used to specify the path of a Certificate Authority (CA) bundle file.
            This file contains trusted CA certificates which uses to verify with server to confirm the identity when making HTTPS requests.
            If the server's SSL certificate cannot be validated against the CA bundle, the request will fail with an SSL error.

            By default, SSL/TLS authentication is bypassed, even if the request URL uses HTTPS.

        @param 
            enable:boolean  True/False
                To enable SSL/TLS authentication, set the enable parameter to True.
                To bypass SSL/TLS authentication, set the enable parameter to False.
            cert_path:str  The absolute path of .crt, .pem file.

        @return
            NO_ERROR
            PARAMETER_TYPE_ERROR
            FILE_NOT_EXIST_ERROR
        """
        if not isinstance(enable, bool) or not isinstance(cert_path, str):
            return ERROR_CODE.PARAMETER_TYPE_ERROR
        
        # Only enable == true and to verify 'cert_path' is a legal file.
        # when enable == False, do not verify 'cert_path'. But it will be recorded into HttpRequestOptions. 
        # Even though 'cert_path' been recorded, but it will not be used.
        if enable and not os.path.isfile(cert_path):
            return ERROR_CODE.FILE_NOT_EXIST_ERROR

        self.__request_options.is_enable_certificate = enable
        self.__request_options.certificate_path = cert_path
        lp("cert_state = " + str(enable) + ", cert_path = " + str(cert_path))
        return ERROR_CODE.NO_ERROR
    

    def _set_callback(self, callback_instance:ABC):
        """
        @brief
            This method is used to specify callback functions for receiving response content.

        @param 
            callback_instance:ABC    An instance of a subclass of DataReceiver.

        @return 
            NO_ERROR
            PARAMETER_TYPE_ERROR
        """

        from httpclient.data_receiver import DataReceiver

        if isinstance(callback_instance, DataReceiver):
            self.__response_data_callback = callback_instance.receive_data
            self.__response_headers_callback = callback_instance.receive_headers
            self.__repsonse_progress_callback = callback_instance.receive_progress
        else:
            lp("Parameter must be a subclass instance of DataReceiver.")
            return ERROR_CODE.PARAMETER_TYPE_ERROR

        return ERROR_CODE.NO_ERROR

    def _set_request_headers(self, headers:list):
        """ 
        @brief 
            This method is used to set custom HTTP request headers for a request.
            These headers are sent to the server along with the request, allowing you to customize and modify HTTP headers, 
            such as specifying content types, authorization tokens, user agents, or other custom headers.

        @example:
                headers = [
                    'Custom-type: text/html',
                    .......
                ]

                instance.set_request_headers(headers)
        @param 
            headers:list    A list of request headers.

        @return 
            NO_ERROR
            PARAMETER_TYPE_ERROR
        """
        if not isinstance(headers, list):
            return ERROR_CODE.PARAMETER_TYPE_ERROR

        if headers is not None and len(headers) != 0:
            self.__request_options.request_headers = headers

        return ERROR_CODE.NO_ERROR


    def _set_redirection(self, redirection:bool):
        """ 
        @brief 
            This method is used to enable or disable the automatic following of HTTP redirects. 

        @param 
            redirection:bool   True/False

            True means enable client redirection function. 
            False means disable client redirection function.
            Defualt value is False. Means disable redirection.

        @return 
            NO_ERROR
        """
        if isinstance(redirection, bool):
            self.__request_options.enable_redirection = redirection


    def _set_connect_timeout(self, timeout:int):
        """ 
        @brief 
            This method sets the maximum time that HttpClient will wait for a connection to be established.
            If the connection cannot be established within the specified time, HttpClient will stop attempting 
            to connect and return an error. The time unit is in seconds.

        @param 
            timeout:int   The time of expiration for establishing a connection.

        @return 
            NO_ERROR

        @note
            Default connect timeout is 60s. Minus value is not allowed.
        """
        if self.__is_positive(timeout): 
            self.__request_options.connect_timeout = timeout


    def _set_transfer_check(self, low_speed_time:int, low_speed_limit:int):
        """ 
        @brief 
            The options method are used to detect when data transfer slows down to an unacceptably low rate. 
            This approach is useful when you want to detect slow or stalled network connections, allowing the script 
            to abort if the download speed becomes too slow (or a network disconnect). It helps prevent 
            the download from hanging indefinitely if the connection becomes unstable or very slow.

        @param 
            low_speed_time:int 
                "low_speed_time" specifies the amount of time (in seconds) that the transfer must remain below the speed 
                limit(set by low_speed_limit) before HTTPClient aborts the transfer.
                If the speed stays below the threshold for this duration, HTTPClient will raise an error.

            low_speed_limit:int
                "low_speed_limit" defines the minimum acceptable transfer speed in bytes per second.
                If the transfer speed drops below this limit for the duration specified by 'low_speed_time', HTTPClient 
                will consider the connection too slow and abort the transfer.

        @note
            For example, if user call set_transfer_check(30, 10) means:
                Means network transfer speed consistently drops below 10 Bps and this situation persists for more than 30 seconds, 
                HTTPClient will abandon the current HTTP request, and the execute() method will return ERR_NETWORK_TRANSFER.

        @return 
            A instance of CommonBuilder class
        """
        if self.__is_positive(low_speed_time) and self.__is_positive(low_speed_limit):
            self.__request_options.low_speed_time = low_speed_time
            self.__request_options.low_speed_limit = low_speed_limit
        else:
            lp("Invalid parameters, low_speed_time will set to default value 30 second. \
                  And low_speed_limit will set to 10 bytes/second.")


    def _execute(self):
        """ 
        @brief 
            Performing HTTP (or HTTPS) requests

        @param 
            None

        @return 
            SUCCESS = 1001
            CANCEL = 1002
            ERR_NETWORK_TRANSFER = 1003
            ERR_CONNECT = 1004
            ERR_CA_AUTH = 1005
            ERR_CURLE_HTTP2 = 1006
            ERR_CURLE_SEND = 1007
            ERR_CURLE_RECV = 1008
            ERR_UNKNOWN = 1009
        """
        lp(self.__request_options.toString())
        if pycurl.HTTPGET == self.__request_type:
            return self.__httpclient.get(request_options = self.__request_options, 
                                         response_cb = self.__data_callback,
                                         progress_cb = self.__progress_callback,
                                         response_headers_cb = self.__headers_callback)
            
        elif pycurl.HTTPPOST == self.__request_type:
            return self.__httpclient.post(request_options = self.__request_options, 
                                          post_data = self.__post_data, 
                                          post_data_type = self.__post_data_type,
                                          response_cb = self.__data_callback,
                                          progress_cb = self.__progress_callback,
                                          response_headers_cb = self.__headers_callback)



    def _cancel(self):
        """
        @brief 
            For canceling HTTP (or HTTPS) requests

        @param 
            None

        @return 
            None
        """
        self.__request_cancel = True



    ## Private functions
    def __is_positive(self, num:int):
        if isinstance(num, int) and num > 0: 
            return True
        else:
            return False
        

    def __data_callback(self, data:bytes):
        if self.__request_cancel:
            lp("In __data_cb, cancel url [" + self.__request_options.request_url + "] request.")
            return ABORTED_CALLBACK

        if self.__response_data_callback:
            self.__response_data_callback(data)


    def __headers_callback(self, head_data:bytes):
        if self.__request_cancel:
            lp("In __header_cb, cancel url [" + self.__request_options.request_url + "] request.")
            return ABORTED_CALLBACK
        
        if self.__response_headers_callback:
            self.__response_headers_callback(head_data)


    def __progress_callback(self, down_total_size:int, downloaded_size:int, up_total_size:int, uploaded_size:int):
        if self.__request_cancel:
            lp("In __progress_cb, cancel url [" + self.__request_options.request_url + "] request.")
            return ABORTED_CALLBACK

        if pycurl.HTTPGET == self.__request_type:
            if downloaded_size > 0 and self.__repsonse_progress_callback:
                self.__repsonse_progress_callback(downloaded_size)
        elif pycurl.HTTPPOST == self.__request_type:
            if uploaded_size != 0 and self.__repsonse_progress_callback: 
                self.__repsonse_progress_callback(uploaded_size)
    
    def __client_creator(self, factory: ClientFactoryIF) -> HttpClientInterface:
        return factory.create_client()

    def __init_state(self):
        """
        @brief
            This method is called in the constructor function. Its responsibility is initialization HTTP request resources.

        @param 
            None

        @return 
            None
        """
        self.__request_options = HttpRequestOptions()
        self.__httpclient = self.__client_creator(CreateClientFactory())
        self.__request_cancel = False
        self.__request_type = None
        self.__post_data = None
        self.__post_data_type = pycurl.POSTFIELDS
        
        self.__response_data_callback = None
        self.__response_headers_callback = None
        self.__repsonse_progress_callback = None

    

