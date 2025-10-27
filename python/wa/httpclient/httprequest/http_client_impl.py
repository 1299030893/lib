# -*- coding: utf-8 -*-
import pycurl
from wa.log import lp, ep
from .common import MAX_CONNECT_TIMEOUT, LOW_SPEED_TIME, LOW_SPEED_LIMIT, SUCCESS, \
    CANCEL, ERR_NETWORK_TRANSFER, ERR_CONNECT, ERR_CA_AUTH, ERR_UNKNOWN, ERR_CURLE_HTTP2, \
    ERR_CURLE_SEND, ERR_CURLE_RECV
from io import BytesIO
from .http_client_interface import *


class HttpClientImpl(HttpClientInterface):
    """ 
    @class 
        HttpClientImpl

    @brief
        HttpClientImpl will inherit HttpClientInterface and implement abstract methods 'get' and 'post' 
        from HttpClientInterface.
        This class implements the core functions and is responsible for making actual HTTP requests to the web server.
    """

    def __init__(self):
        """ 
        @brief 
            Constructor
            Initialize resources

        @param 
            None

        @return 
            None
        """
        lp("HttpClientImpl construct()")
        self.__curl = pycurl.Curl()
    
    def __del__(self):
        """ @brief 
            Destructor
            Release resources

        @param 
            None

        @return 
            None
        """
        lp("HttpClientImpl distruct()")
        self.__curl.close()


    def get(self, request_options:HttpRequestOptions, response_cb = None, progress_cb = None, 
                response_headers_cb = None):
        """
        @brief 
            Performs HTTP/HTTPS GET request to get data from web server. 

        @param 
            request_options:HttpRequestOptions     Encapulation all HTTP request parameters

            response_cb=None  This parameter is a callback function that handles response data received from the web server.

            progress_cb=None  This parameter is a callback function that allows you to monitor the progress of a file data transfer.

            response_headers_cb=None  This parameter is a callback function that handles HTTP response headers received from the web server.

        @return 
            SUCCESS = 1001
            CANCEL = 1002
            ERR_NETWORK_TRANSFER = 1003
            ERR_CONNECT = 1004
            ERR_CA_AUTH = 1005
            ERR_UNKNOWN = 1006
        """
        # Change the request method to GET
        self.__curl.setopt(pycurl.HTTPGET, 1)
        return self.__do_request(url = request_options.request_url, 
                                is_https = request_options.is_https, 
                                is_verify = request_options.is_enable_certificate, 
                                certificate_path = request_options.certificate_path,
                                request_headers = request_options.request_headers, 
                                response_callback = response_cb,
                                progress_callback = progress_cb, 
                                response_headers_callback = response_headers_cb, 
                                connect_timeout = request_options.connect_timeout, 
                                low_speed_time = request_options.low_speed_time,
                                low_speed_limit = request_options.low_speed_limit, 
                                enable_redirect = request_options.enable_redirection)
    

    def post(self, request_options:HttpRequestOptions, post_data:bytes, post_data_type:int,
                response_cb = None, progress_cb = None, response_headers_cb = None):
        """
        @brief 
            Performs HTTP/HTTPS POST request to submit data to web server.

        @param 
            request_options:HttpRequestOptions     Encapulation all HTTP request parameters

            post_data:bytes           A bytes array data(already convert it to utf-8) to be POST.

            post_data_type:int        Instructs PycURL to send specific data type as the body of the request.

            response_cb=None  This parameter is a callback function that handles response data received from the web server.

            progress_cb=None  This parameter is a callback function that allows you to monitor the progress of a file data transfer.

            response_headers_cb=None  This parameter is a callback function that handles HTTP response headers received from the web server.

        @return 
            SUCCESS = 1001
            CANCEL = 1002
            ERR_NETWORK_TRANSFER = 1003
            ERR_CONNECT = 1004
            ERR_CA_AUTH = 1005
            ERR_UNKNOWN = 1006
        """
        # Change the request method to POST
        self.__curl.setopt(pycurl.POST, 1)
        self.__curl.setopt(post_data_type, post_data) 
        return self.__do_request(url = request_options.request_url, 
                                is_https = request_options.is_https, 
                                is_verify = request_options.is_enable_certificate, 
                                certificate_path = request_options.certificate_path,
                                request_headers = request_options.request_headers, 
                                response_callback = response_cb,
                                progress_callback = progress_cb, 
                                response_headers_callback = response_headers_cb, 
                                connect_timeout = request_options.connect_timeout, 
                                low_speed_time = request_options.low_speed_time,
                                low_speed_limit = request_options.low_speed_limit, 
                                enable_redirect = request_options.enable_redirection)

    def __do_request(self, url:str, is_https:bool, is_verify:bool, certificate_path:str,
            request_headers = [], response_callback = None, 
            progress_callback = None, response_headers_callback = None, connect_timeout = MAX_CONNECT_TIMEOUT, 
            low_speed_time = LOW_SPEED_TIME, low_speed_limit = LOW_SPEED_LIMIT, enable_redirect:bool = False):
        """
        @brief 
            Sets options for PycURL and performs HTTP/HTTPS GET or POST requests to submit data to a web server.

        @param 
            url:str                 Request url

            is_https:bool           True indicates that the request URL type is HTTPS. Otherwise, the type is HTTP.

            is_verify:bool          True means the request requires SSL/TLS authentication, while False indicates that it does not.

            certificate_path:str    An absolute path to the certificate file (e.g., .crt, .pem).

            request_headers=[]      Custome request hreaders.
                                    ``` example:
                                        headers = [
                                            'Custom-Header: CustomValue',
                                            'Custom-Example: HelloWorld',
                                        ]
                                    ```
            response_callback=None  This callback function handles response data received from the web server.

            progress_callback=None  This callback function allows you to monitor the progress of a file data transfer.

            response_headers_callback=None  This callback function handles HTTP response headers received from the web server.

            connect_timeout = 60    This parameter sets the maximum time that HttpClient will wait for a connection to be established.

            low_speed_time = 30     
            low_speed_limit = 10    low_speed_time and low_speed_limit are used to detect when data transfer slows down 
                                    to an unacceptably low rate.

            enable_redirect:bool = False    True enable client redirect option. False disable client redirect option.
                                            Defualt value is False.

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
        # 1. set request url
        self.__curl.setopt(pycurl.URL, url)
    
        # 2. set request header
        if request_headers is not None and len(request_headers) != 0:
            self.__curl.setopt(pycurl.HTTPHEADER, request_headers)

        # 3. set response callback, which using to receive data.
        if response_callback is not None:
            self.__curl.setopt(pycurl.WRITEFUNCTION, response_callback)

        # 4. set response headers callback, which using to receive response headers.
        if response_headers_callback is not None:
            self.__curl.setopt(pycurl.HEADERFUNCTION, response_headers_callback)

        # 5. progress callback, which using to receive data download progress.
        if progress_callback is not None:
            # Since libcurl 7.32.0 PROGRESSFUNCTION is deprecated; 
            self.__curl.setopt(pycurl.XFERINFOFUNCTION, progress_callback) 
            # must set Flase, because default is True. True means disable progress callback.
            self.__curl.setopt(pycurl.NOPROGRESS, False)  
        
        # 6. enable verify
        if is_https:
            SUPPORT_CIPHERS = "ECDHE-ECDSA-AES256-CCM:ECDHE-RSA-AES256-GCM-SHA384:!CHACHA20"
            self.__curl.setopt(pycurl.SSL_CIPHER_LIST, SUPPORT_CIPHERS)
            self.__curl.setopt(pycurl.SSLVERSION, pycurl.SSLVERSION_TLSv1_2)
            if is_verify:
                self.__curl.setopt(pycurl.SSL_VERIFYPEER, 1) 
                self.__curl.setopt(pycurl.SSL_VERIFYHOST, 2)
                if len(certificate_path) != 0:
                    self.__curl.setopt(pycurl.CAINFO, certificate_path)
            else:
                # Why do not need call SSL_VERIFYHOST,0 ?
                # answer:
                #   SSL_VERIFYPEER option focus on the legality of certificate file
                #   SSL_VERIFYHOST option focus on the "hostname" in certificate file is same with request "hostname"
                #   if do not config SSL_VERIFYPEER, means ignore CA verify, due CA does not verify, 
                #   so the hostname in CA also does not need verify. 
                self.__curl.setopt(pycurl.SSL_VERIFYPEER, 0)

        # 7. redirectory
        if enable_redirect:
            self.__curl.setopt(pycurl.FOLLOWLOCATION, 1)

        # 8. connect time out
        if connect_timeout != MAX_CONNECT_TIMEOUT and connect_timeout > 0:
            self.__curl.setopt(pycurl.CONNECTTIMEOUT, connect_timeout)
        else:
            self.__curl.setopt(pycurl.CONNECTTIMEOUT, MAX_CONNECT_TIMEOUT)
            lp("Connect timeout default value (" + str(MAX_CONNECT_TIMEOUT)+ "s)." )

        # 9. transfer timeout is 0. Means never terminate process.
        self.__curl.setopt(pycurl.TIMEOUT, 0)

        # 10. prevent download from hanging indefinitely if the connection becomes unstable or very slow.
        self.__curl.setopt(pycurl.LOW_SPEED_TIME, low_speed_time) 
        self.__curl.setopt(pycurl.LOW_SPEED_LIMIT, low_speed_limit)
        
        try:
            lp("Start url: " + str(url))
            self.__curl.perform()
            rep_code = self.__curl.getinfo(pycurl.RESPONSE_CODE)
            lp("Response Code: " + str(rep_code))
        except Exception as e:
            return self.__error_handle(e.args[0], e)
        
        return SUCCESS
    
    def __error_handle(self, code:int, exception):
        if 42 == code: #(42, Callback aborted )
            lp(f"Cancel: {exception}")
            return CANCEL
        
        ep(f"Exception: {exception}")
        # (6, 'Could not resolve host: xxx.xxx.xx')
        if 6 == code: 
            return ERR_CONNECT
        # (28, 'network speed too slow. download speed is less than 10 bytes per second, under this situation more than 30 seconds.
        # then pycurl exit,and return ERR_NETWORK_TRANSFER')
        elif 28 == code: 
            return ERR_NETWORK_TRANSFER
        # (77, 'error setting certificate verify locations:\n  CAfile: ./ssl/server.crt\n  CApath: none')
        elif 77 == code: 
            return ERR_CA_AUTH
        # (16, A problem was detected in the HTTP2 framing layer)
        elif 16 == code:
            return ERR_CURLE_HTTP2
        # (55, Failed sending network data.)
        elif 55 == code:
            return ERR_CURLE_SEND
        # (56, 'Failure with receiving network data.')
        elif 56 == code:
            return ERR_CURLE_RECV
        else:
            return ERR_UNKNOWN # other error
    
