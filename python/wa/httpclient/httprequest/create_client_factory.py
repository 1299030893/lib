# -*- coding: utf-8 -*-

from .http_client_impl import HttpClientImpl
from .client_factory import ClientFactoryIF
from .http_client_interface import HttpClientInterface


class CreateClientFactory(ClientFactoryIF):
    """ 
    @class 
        CreateClientFactory

    @brief
        CreateClientFactory will inherit ClientFactoryIF and implement abstract method 'create_client'.
        This class will be used to create an instance of class HTTPClientImpl.

    @return
        Return an instance of class HTTPClientImpl.
    """
    def create_client(self) -> HttpClientInterface:
        return HttpClientImpl()