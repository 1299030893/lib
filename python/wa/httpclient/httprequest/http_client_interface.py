from abc import ABC, abstractmethod
from .http_request_options import HttpRequestOptions

class HttpClientInterface(ABC):
    """ 
    @class 
        HttpClientInterface

    @brief
        This class serves as the parent for HttpClientImpl and contains two abstract methods.
    """
    @abstractmethod
    def get(self, request_options:HttpRequestOptions, 
            response_cb = None, 
            progress_cb = None, 
            response_headers_cb = None):
        pass
    
    @abstractmethod
    def post(self, request_options:HttpRequestOptions, 
            post_data:bytes,
            post_data_type:int,
            response_cb = None, 
            progress_cb = None, 
            response_headers_cb = None):
        pass