# -*- coding: utf-8 -*-
from httpclient.httprequest import CommonBuilder
from httpclient.httprequest import ERROR_CODE
from wa.log import ep
import sys

class PostRequestBuilder(CommonBuilder):
    """ 
    @class 
        PostRequestBuilder

    @brief 
        An exported class that inherits from CommonBuilder.
        This class is used to perform HTTP (or HTTPS) POST requests.

    @exported methods
        set_url(url:str)

        set_certificate(enable:bool, cert_path:str)

        set_response_callback(callback_instance:ABC)

        set_request_headers(headers:list)

        set_connect_timeout(timeout:int)

        set_transfer_check(low_speed_time:int, low_speed_limit:int)

        set_redirection(redirection:bool)

        execute()
        
        cancel()

        All the listed methods inherit from CommonBuilder. You can find a detailed description of them in CommonBuilder.
    """
    def __init__(self):
        """ 
        @brief 
            Called after the instance has been created (by __new__()), but before it is returned to the caller. 
            The arguments are those passed to the class constructor expression. If a base class has an __init__() method, 
            the derived class’s __init__() method, if any, must explicitly call it to ensure proper initialization of the base class part of the instance; 

            for example: 
                super().__init__([args...]).

            https://docs.python.org/3/reference/datamodel.html#object.__init__

        @param 
            None

        @return 
            None
        """
        super().__init__()


    def __del__(self):
        """ @brief 
            Called when the instance is about to be destroyed. This is also called a finalizer or (improperly) a destructor. 
            If a base class has a __del__() method, the derived class’s __del__() method, if any, must explicitly call it to ensure proper 
            deletion of the base class part of the instance.

            https://docs.python.org/3/reference/datamodel.html#object.__del__

        @param 
            None

        @return 
            None
        """
        super().__del__()

    def __enter__(self):
        """ @brief 
            Enter the runtime context related to this object. The with statement will bind this method’s
            return value to the target(s) specified in the as clause of the statement, if any.

            https://docs.python.org/3/reference/datamodel.html#object.__enter__
        @param 
            None

        @return 
            GetRequestBuilder instance
        """
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """ @brief 
            Exit the runtime context related to this object. The parameters describe the exception that caused the context to be exited. 
            If the context was exited without an exception, all three arguments will be None.

            If an exception is supplied, and the method wishes to suppress the exception (i.e., prevent it from being propagated), 
            it should return a true value. Otherwise, the exception will be processed normally upon exit from this method.

            Note 
            that __exit__() methods should not reraise the passed-in exception; this is the caller’s responsibility.

            https://docs.python.org/3/reference/datamodel.html#object.__exit__
        @param 
            None

        @return 
            None
        """
        super()._close()


    def post_raw_data(self, data:str):
        """ 
        @brief 
            This method is used to specify data(type of string) to be sent in the body of an HTTP POST request.

            You can directly send raw data, such as JSON, XML, text, or HTML, to the web server, 
            so long as you set the appropriate MIME type in the HTTP headers for your POST request.

        @param     
            data: A string data to be POST.

        @return 
            An instance of PostRequestBuilder

        @exception
            raise ValueError(PARAMETER_TYPE_ERROR)
            raise ValueError(PARAMETER_EMPTY_ERROR)

        @example
            Please run python3 HTTPServer.py first.
            
            import wa
            import os
            import time
            import threading
            import json
            import hashlib


            CERT_PATH = "./all_case/ssl/server.crt"
            class Receiver(wa.DataReceiver):

                def receive_data(self, data):
                    # print server response content, when post finished.
                    print(data.decode('utf-8'))

                def receive_progress(self, handled_size:int):
                    wa.lp("handled size -> " + str(handled_size))

                def receive_headers(self, head_item:bytes):
                    wa.lp("HeaderItem -> " + str(head_item))

        
            def Post_json_data_example_with_SSL():
                headers = [
                    'Content-type: application/json'
                ]

                raw_data = '{"weather": "天気がとてもいいです","date": "2023-05-01","city":"Tokyo"}'
                wa.lp("post length:" + str(len(raw_data.encode('utf-8'))))
                real_cert_path = os.path.abspath(CERT_PATH)
                receive = Receiver()
                prb = wa.PostRequestBuilder() \
                    .set_url("https://localhost:11250") \
                    .post_raw_data(raw_data) \
                    .set_certificate(True, real_cert_path) \
                    .set_response_callback(receive) \
                    .set_request_headers(headers)# certificate is True
                
                retCode = prb.execute()
                wa.lp("Post json return code:" + str(retCode))

                if __name__ == '__main__':
                    Post_json_data_example_with_SSL()

        More examples please refer to all_case/post_request_builder_examples.py
        """
        if isinstance(data, str) == False:
            self.__error_check__(ERROR_CODE.PARAMETER_TYPE_ERROR)
        # type of string data will be converted into type of bytes
        ret = super()._set_post_raw_data(data.encode('utf-8'))
        self.__error_check__(ret)

        return self
    
    def post_raw_file(self, file_data:bytes):
        """ 
        @brief 
            This method is used to specify file_data(type of bytes) to be sent in the body of an HTTP POST request. 
            
            You can directly send raw byte data to the web server, such as ordinary file, video file, etc
            so long as you set the appropriate MIME type in the HTTP headers for your POST request.

        @param     
            data: A bytes array data to be POST.

        @return 
            An instance of PostRequestBuilder

        @exception
            raise ValueError(PARAMETER_TYPE_ERROR)
            raise ValueError(PARAMETER_EMPTY_ERROR)

        @example
            Please run python3 HTTPServer.py first.

            import wa
            import os
            import time

            class Receiver(wa.DataReceiver):
                receiveData = ""
                upload_size = 0

                def receive_data(self, data):
                    self.receiveData = data.decode('utf-8')

                def receive_progress(self, handled_size:int):
                    self.upload_size = handled_size
                    wa.lp("handled size -> " + str(handled_size))

                def receive_headers(self, head_item:bytes):
                    wa.lp("HeaderItem -> " + str(head_item))


            def Post_file_example_without_SSL():
                headers = [
                    'Content-Type: video/mp4'
                ]
                file_path = os.path.abspath("./all_case/Sony_test.mp4")
                with open(file_path, 'rb') as f:
                    file_data = f.read()

                receive = Receiver()
                request = wa.PostRequestBuilder()
                request.set_url("https://localhost:11250")
                request.post_raw_file(file_data)
                request.set_certificate(False, "")
                request.set_response_callback(receive)
                request.set_request_headers(headers)
                ret = request.execute()
                wa.lp("Post file return value: " + str(ret))

                if __name__ == '__main__':
                    Post_file_example_without_SSL()

        More examples please refer to all_case/post_request_builder_examples.py
        """
        
        ret = super()._set_post_raw_data(file_data)
        self.__error_check__(ret)
        
        return self    
    
    def __error_check__(self, ret):
        if ERROR_CODE.NO_ERROR != ret:
            ep(f"{__file__} -> {sys._getframe(1).f_code.co_name} : {ret}")
            raise ValueError(ret)