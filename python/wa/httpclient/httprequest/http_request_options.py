# -*- coding: utf-8 -*-

from dataclasses import dataclass
from .common import *

@dataclass
class HttpRequestOptions:
    """
    @class 
        HttpRequestOptions

    @brief
        HttpRequestOptions is a data class that contains the following attributes:
            request_url: str
            is_https: bool
            is_enable_certificate: bool
            certificate_path: str
            request_headers: list
            enable_redirection: bool
            connect_timeout: int
            low_speed_time: int
            low_speed_limit: int
    """
    request_url = None
    is_https = False
    is_enable_certificate = False
    certificate_path = None
    request_headers = []
    enable_redirection = False
    connect_timeout = MAX_CONNECT_TIMEOUT
    low_speed_time = LOW_SPEED_TIME
    low_speed_limit = LOW_SPEED_LIMIT

    def toString(self):
        return f"url= {self.request_url}, \
            \nis_https= {self.is_https}, \
            \nis_enable_cert={self.is_enable_certificate} \
            \ncert_path= {self.certificate_path}, \
            \nheaders={self.request_headers} \
            \nredirection={self.enable_redirection} \
            \nconnect_timeout={self.connect_timeout} \
            \nlow_speec_time = {self.low_speed_time}, \
            \nlow_speed_limit={self.low_speed_limit}"
