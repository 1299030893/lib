# -*- coding: utf-8 -*-

from .httprequest import *

class GetRequestBuilder(CommonBuilder):
    """ 
    @class 
        GetRequestBuilder

    @brief 
        An exported class that inherits from CommonBuilder.
        This class is used to perform HTTP (or HTTPS) GET requests.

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
            the derived class's __init__() method, if any, must explicitly call it to ensure proper initialization of the base class part of the instance; 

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
            If a base class has a __del__() method, the derived class's __del__() method, if any, must explicitly call it to ensure proper 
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
            Enter the runtime context related to this object. The with statement will bind this method's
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
            that __exit__() methods should not reraise the passed-in exception; this is the caller's responsibility.

            https://docs.python.org/3/reference/datamodel.html#object.__exit__
        @param 
            None

        @return 
            None
        """
        super()._close()
