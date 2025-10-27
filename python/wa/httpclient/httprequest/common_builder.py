from abc import ABC
from .http_requester import HttpRequester
from .common import ERROR_CODE
from wa.log import lp, ep
import sys


class CommonBuilder(HttpRequester):
    """ 
    @class 
        CommonBuilder

    @brief 
        This is a parent class of GetRequestBuilder and PostRequestBuilder, encapsulating general functions, 
        like set_rul, set_certificate, set_response_callback,etc.
    """

    def __init__(self):
        """ @brief 
            Constructor

        @param 
            None

        @return 
            None
        """
        super().__init__()

    def __del__(self):
        """ @brief 
            Destructor

        @param 
            None

        @return 
            None
        """
        super().__del__()

    def __error_check__(self, ret):
        if ERROR_CODE.NO_ERROR != ret:
            ep(f"{__file__} -> {sys._getframe(1).f_code.co_name} : {ret}")
            raise ValueError(ret)

    def set_url(self, url:str):
        """ 
        @brief 
            set_url() method is used to specify the URL to request resources from Web server.
            This method must be called for making HTTP requests, as it sets the address of the resource 
            you want to interact with — for example, downloading a file or making an Restful API call.

        @param 
            url:str  Type of string. A legal HTTP(or HTTPS) url.

        @return 
            A instance of CommonBuilder class

        @exception
            raise ValueError(PARAMETER_EMPTY_ERROR)
            raise ValueError(PARAMETER_TYPE_ERROR)
            raise ValueError(REQUEST_URL_ERROR)
            raise ValueError(UNSUPPORT_CLASS_TYPE_ERROR)

        @url example
            ``` # Valid
                    "https://localhost:11250",                      # Valid
                    "HTTPS://sub.domain.example.com/path?query=1",  # Valid
                    "http://example.com/path#fragment",             # Valid
                    "https://chatgpt.com/c/92e80724-10b5-451e-87ef-42c5d9ff389d",   # Valid
                    "http://example.com:8080",        # Valid
                    "http://example.com/path",        # Valid
                    "http://192.168.1.1",             # Valid IPv4
                    "http://192.168.1.1:8080",        # Valid IPv4 with port
                    "http://255.255.255.255",         # Valid max IPv4
                    "http://0.0.0.0",                 # Valid min IPv4

                # Invalid
                    "https:://sub.domain.example.com/path?query=1", # InValid (two colons)
                    "https://:11250",                               
                    "http://256.256.256.256",         # Invalid (IPv4 out of range)
                    "http://192.168.1",               # Invalid (Incomplete IPv4)
                    "http://192.168.1.1.1",           # Invalid (Too many octets)
                    "http://192.168.01.1",            # InValid (IPv4 allows leading zeros)
                    "ftp://example.com",              # Invalid (wrong protocol)
                    "http://example",                 # Invalid (no TLD)
                    "http://-example.com",            # Invalid (hyphen at start)
                    "http://example-.com",            # Invalid (hyphen at end)
                    "http://example.c",               # Invalid (TLD too short)
                    "http://.com",                    # Invalid (no domain name)
                    "http://example..com",            # Invalid (consecutive dots)
            ```
        """
        ret = super()._set_url(url)
        self.__error_check__(ret)
        
        return self
        
    def set_certificate(self, enable:bool, cert_path:str):
        """ 
        @brief 
            set_certificate() method is used to specify the path of a Certificate Authority (CA) bundle file for HTTP requests.
            This file contains trusted CA certificates that HttpClient uses to verify identity with the server when making HTTPS requests.
            If the server's SSL certificate cannot match the CA bundle file, the request will fail then throw an error.

            Typically, to enable HTTPS SSL/TLS authentication, set the enable parameter to True.
            To bypass SSL/TLS authentication, set the enable parameter to False.
            By default, SSL/TLS authentication is bypassed, even if the request URL uses HTTPS.

        @param 
            enable:bool    True means need do SSL/TLS authentication. Otherwise bypass SSL/TLS auth.
            cert_path:str  The absolute path of .crt, .pem file.

        @return 
            A instance of CommonBuilder class

        @exception
            raise ValueError(PARAMETER_TYPE_ERROR)
            raise ValueError(FILE_NOT_EXIST_ERROR)
        """
        ret = super()._enable_certificate(enable, cert_path)
        self.__error_check__(ret)

        return self
    
    def set_response_callback(self, callback_instance:ABC):
        """
        @brief
            This method is used to specify callback functions for receiving response data.
            The detail information of callback functions, please refer class DataReceiver.

        @param
            callback_instance:ABC   An instance of a subclass of DataReceiver.

        @return
            A instance of CommonBuilder class

        @exception
            raise ValueError(PARAMETER_TYPE_ERROR)
        """
        ret = super()._set_callback(callback_instance)
        self.__error_check__(ret)

        return self
    

    def set_request_headers(self, headers:list):
        """ 
        @brief
            set_request_headers() method is used to set custom HTTP(or HTTPS) headers for a request.
            This method allows you to customize and modify HTTP headers, such as specifying content types,
            authorization tokens, user agents, or other custom headers.

        @example:
                headers = [
                    'Custom-type: text/html',
                    .......
                ]

                instance.set_request_headers(headers)
        @param 
            headers:list    A list of request headers.

        @return 
            A instance of CommonBuilder class
        """
        ret = super()._set_request_headers(headers)
        self.__error_check__(ret)
        return self

    def set_connect_timeout(self, timeout:int):
        """
        @brief 
            set_connect_timeout() method can set the maximum time that HTTPClient will wait for a connection 
            to be established.
            If the connection cannot be established within the specified time, HTTPClient will stop attempting 
            to connect and return an error. The time unit is in seconds.

        @param 
            timeout:int   Expiration time for establishing a connection.

        @return 
            A instance of CommonBuilder class

        @note
            Default connection timeout is 60s. Minus value is not allowed.
        """
        super()._set_connect_timeout(timeout)
        return self
    

    def set_transfer_check(self, low_speed_time:int, low_speed_limit:int):
        """
        @brief 
            set_transfer_check() is an optional method which is used to detect data transfer slows 
            down to an unacceptably low rate. 

            This approach is useful when you want to detect slow or stalled network connections, allowing the script 
            to abort if the download speed becomes too slow (in the case of a network disconnect). 
            It helps prevent the download from hanging indefinitely if the connection becomes unstable or very slow.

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
            Default value is 30s, 10Bps. It means, download speed is less than 10 bytes per second, 
            under this situation more than 30 seconds, HTTPClient will abort the transfer, then return an error.

        @return 
            A instance of CommonBuilder class
        """
        super()._set_transfer_check(low_speed_time, low_speed_limit)
        return self
    
    def set_redirection(self, redirection:bool):
        """ 
        @brief 
            set_redirection() is used to enable or disable the automatic following of HTTP redirects. 

        @param 
            redirection:bool   True/False
            True enable client redirection function. 
            False disable client redirection function.

        @note
            Defualt value is False.

        @return 
            NO_ERROR
        """
        if isinstance(redirection, bool):
            super()._set_redirection(redirection)
        else:
            lp("Parameter type not correct. Url redirection will set to default value False.")

        return self

    
    def execute(self):
        """ 
        @brief 
            For making HTTP (or HTTPS) requests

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
        return super()._execute()

    def cancel(self):
        """ 
        @brief 
            For canceling HTTP (or HTTPS) requests

        @param 
            None

        @return 
            None
        """
        super()._cancel()