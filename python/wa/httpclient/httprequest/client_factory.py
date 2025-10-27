from abc import ABC, abstractmethod

class ClientFactoryIF(ABC):
    """ 
    @class 
        ClientFactoryIF

    @brief 
        Factory interface, provide definition of abstract method 'create_client'.
        This interface will implement by create_client_factory.py
    """
    @abstractmethod
    def create_client(self):
        pass
