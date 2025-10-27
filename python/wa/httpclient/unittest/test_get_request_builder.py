import unittest
import pycurl
import wa
import subprocess
import time
from unittest.mock import Mock
from unittest.mock import patch, MagicMock
from io import BytesIO
import threading
import os


class ReceiverData(wa.DataReceiver):
    def receive_data(self, data):
        wa.lp(str(data))
            
    def receive_progress(self, handled_size):
        wa.lp("ReceiverData -> " + str(handled_size))

    def receive_headers(self, head_item:bytes):
        string_data = head_item.decode('utf-8')
        wa.lp("HeaderItem -> " + string_data)

class CusGetRequestBuilder(wa.CommonBuilder):
    def __init__(self):
        super().__init__()


def work_thread(request, self):
    ret = request.execute()
    self.assertEqual(ret, wa.CANCEL)


#############################################################################################
#
#  Definition Test Class: TestGetRequestBuilderFunctions
#
#############################################################################################
class TestGetRequestBuilderFunctions(unittest.TestCase):
    # setUp() is a preset method, it will be called when each cases execute. When setUp() done success whatever testcase 
    # success or not, tearDown() will be called. setUp(), tearDown(), are called once per test run.
    def setUp(self):
        self.request = wa.GetRequestBuilder()
        self.receiver = ReceiverData()
        self.cusRequest = CusGetRequestBuilder()


    def tearDown(self):
        self.request = None
        self.receiver = None
        self.cusRequest = None


    # only call onece
    @classmethod
    def setUpClass(cls):
        cls.request = None
        cls.receiver = None
        cls.cusRequest = None

    @classmethod
    def tearDownClass(cls):
        pass




    #############################################################################################
    #
    #   set_rul() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_url_domain_is_localhost(self):
        obj = self.request.set_url("https://localhost:11250")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "https://localhost:11250")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_url_http_protocol_lowercase(self):
        obj = self.request.set_url("https://localhost:11250/path?query")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "https://localhost:11250/path?query")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_url_http_protocol_upercase(self):
        obj = self.request.set_url("HTTP://localhost:11250/path?query")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "HTTP://localhost:11250/path?query")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_with_query_parameter(self):
        obj = self.request.set_url("HTTPS://sub.domain.example.com/path?query=1")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "HTTPS://sub.domain.example.com/path?query=1")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_url_with_port(self):
        obj = self.request.set_url("http://example.com:8080")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://example.com:8080")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_with_fragment_identify(self):
        obj = self.request.set_url("http://example.com/path#fragment")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://example.com/path#fragment")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_with_path_and_urlid(self):
        obj = self.request.set_url("https://chatgpt.com/c/92e80724-10b5-451e-87ef-42c5d9ff389d")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "https://chatgpt.com/c/92e80724-10b5-451e-87ef-42c5d9ff389d")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_url_with_path(self):
        obj = self.request.set_url("http://example.com/path")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://example.com/path")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_domain_is_ip(self):
        obj = self.request.set_url("http://192.168.1.1")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://192.168.1.1")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)
    
    def test_set_url_domain_is_ip_and_port(self):
        obj = self.request.set_url("http://192.168.1.1:11500")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://192.168.1.1:11500")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_domain_is_max_ipv4(self):
        obj = self.request.set_url("http://255.255.255.255")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "http://255.255.255.255")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)

    def test_set_url_domain_is_min_ipv4(self):
        obj = self.request.set_url("https://0.0.0.0")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "https://0.0.0.0")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_url_key_value(self):
        obj = self.request.set_url("https://www.baidu.com/path=#aa")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        #print(obj.__dict__)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, "https://www.baidu.com/path=#aa")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)

    def test_set_subdomain(self):
        obj = self.request.set_url("https://ps6thqpg78.execute-api.cn-north-1.amazonaws.com.cn/deploy/index/get_access_token")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        #print(obj.__dict__)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], pycurl.HTTPGET)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url,
                                 "https://ps6thqpg78.execute-api.cn-north-1.amazonaws.com.cn/deploy/index/get_access_token")
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, True)
    
    def test_set_url_ipaddress_leading_zero_disallowed_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://192.168.01.1:8080")
        # Verify the exception message
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)
       

    def test_set_url_ipaddress_outof_range_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://256.128.113.76/path")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_two_colons_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("https:://sub.domain.example.com/path?query=1")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_domain_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("https://:11250")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_incomplete_ipaddress_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://192.168.1")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_too_long_ipaddress_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://192.168.1.1.1")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_protocol_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("ftp://example.com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_consecutive_dots_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://example..com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_hyphen_at_start_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://-example.com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_hyphen_at_end_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://example-.com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_no_top_level_domain_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://example")

    def test_set_url_no_top_level_domain_too_short_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("http://example.c")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_no_domain_name_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("https://.com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_slant_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("https:/www.baidu.com")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.REQUEST_URL_ERROR)

    def test_set_url_parameter_empty_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url("")

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_EMPTY_ERROR)

    def test_set_url_parameter_type_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_url(10)

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_url_unsupport_class(self):
        with self.assertRaises(ValueError) as context:
            self.cusRequest.set_url("https://www.google.com")

        wa.lp(type(context.exception.args[0]))
        wa.lp(type(wa.ERROR_CODE.UNSUPPORT_CLASS_TYPE_ERROR))

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.UNSUPPORT_CLASS_TYPE_ERROR)




    #############################################################################################
    #
    #   set_certificate() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_certificate_normal(self):
        ca_abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        obj = self.request.set_certificate(True, ca_abs_path)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_enable_certificate, True)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].certificate_path, ca_abs_path)

    def test_set_certificate_normal2(self):
        ca_abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        obj = self.request.set_certificate(False, ca_abs_path)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_enable_certificate, False)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].certificate_path, ca_abs_path)

    def test_set_certificate_first_parameter_type_error(self):
        with self.assertRaises(ValueError) as context:
            ca_abs_path = os.path.abspath("./wa/plugin/cacert.pem")
            self.request.set_certificate(1, ca_abs_path)
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_certificate_second_parameter_type_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_certificate(False, 10)
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_certificate_second_parameter_type_error2(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_certificate(True, 10)
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_certificate_file_not_exist(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_certificate(True, "/etc/ssl/ca-certificate.crt")
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.FILE_NOT_EXIST_ERROR)

    def test_set_certificate_empty_certpath(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_certificate(True, "")
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.FILE_NOT_EXIST_ERROR)




    #############################################################################################
    #
    #   set_response_callback() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_response_callback_none(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_response_callback(None)

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_response_callback_none2(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_response_callback("None")
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_response_callback_parameter_is_number_error(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_response_callback(10)
        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_response_callback_correct(self):
        obj = self.request.set_response_callback(self.receiver)
        self.assertIsInstance(obj, wa.GetRequestBuilder)





    #############################################################################################
    #
    #   set_request_headers() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_request_headers_none(self):
        with self.assertRaises(ValueError) as context:
            self.request.set_request_headers(None)

        self.assertEqual(context.exception.args[0], wa.ERROR_CODE.PARAMETER_TYPE_ERROR)

    def test_set_request_headers_empty_list(self):
        obj = self.request.set_request_headers([])
        self.assertIsInstance(obj, wa.GetRequestBuilder)

    def test_set_request_headers_list(self):
        headers = ['Content-type: application/json']
        obj = self.request.set_request_headers(headers)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(obj.__dict__['_HttpRequester__request_type'], None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].request_url, None)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_https, False)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].is_enable_certificate, False)
        self.assertEqual(obj.__dict__['_HttpRequester__request_options'].certificate_path, None)
        self.assertEqual(len(obj.__dict__['_HttpRequester__request_options'].request_headers), 1)





    #############################################################################################
    #
    #   set_redirection() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_redirection_as_true(self):
        self.request.set_redirection(True)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].enable_redirection, True)
        

    def test_set_redirection_as_false(self):
        self.request.set_redirection(False)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].enable_redirection, False)

    def test_set_redirection_error_type(self):
        self.request.set_redirection("False")
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].enable_redirection, False)

    def test_set_redirection_error_type2(self):
        self.request.set_redirection(10)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].enable_redirection, False)

    def test_set_redirection_error_type3(self):
        self.request.set_redirection(None)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].enable_redirection, False)



    #############################################################################################
    #
    #   set_connect_timeout() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_connect_timeout_normal(self):
        obj = self.request.set_connect_timeout(10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].connect_timeout, 10)

    def test_set_connect_timeout_abnormal(self):
        obj = self.request.set_connect_timeout(-10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].connect_timeout, 60)

    def test_set_connect_timeout_zero_abnormal2(self):
        obj = self.request.set_connect_timeout(0)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].connect_timeout, 60)

    def test_set_connect_timeout_error_type(self):
        obj = self.request.set_connect_timeout("abc")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].connect_timeout, 60)




    #############################################################################################
    #
    #   set_transfer_check() normal & abnormal cases
    #   
    #############################################################################################
    def test_set_transfer_check_normal(self):
        obj = self.request.set_transfer_check(20, 5)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 20)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 5)

    def test_set_transfer_check_first_parameter_abnormal(self):
        obj = self.request.set_transfer_check(-30, 10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_both_parameter_abnormal(self):
        obj = self.request.set_transfer_check(-30, -10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_second_parameter_abnormal(self):
        obj = self.request.set_transfer_check(30, -10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_parameter_type_is_string(self):
        obj = self.request.set_transfer_check("abc", "10")
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_parameter_is_zero(self):
        obj = self.request.set_transfer_check(0, 0)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_parameter_is_zero2(self):
        obj = self.request.set_transfer_check(10, 0)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    def test_set_transfer_check_parameter_is_zero3(self):
        obj = self.request.set_transfer_check(0, 10)
        self.assertIsInstance(obj, wa.GetRequestBuilder)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_time, 30)
        self.assertEqual(self.request.__dict__['_HttpRequester__request_options'].low_speed_limit, 10)

    #############################################################################################
    #
    #   with keywords support test
    #   
    #############################################################################################
    @patch('pycurl.Curl')
    def test_with_keyword_testcase(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.return_value = wa.SUCCESS
        with wa.GetRequestBuilder() as request:
            request.set_url("https://httpstat.us/200")
            request.set_transfer_check(30, 10)
            request.set_response_callback(self.receiver)
            request.set_request_headers([])
            request.set_connect_timeout("10")
            ret = request.execute()
            self.assertEqual(ret, wa.SUCCESS)


    #############################################################################################
    #
    #   execute() normal & abnormal cases
    #   
    #############################################################################################
    '''
        assert return value is SUCCESS
    '''
    def test_execute_normal(self):
        obj = self.request.set_url("https://www.baidu.com/")\
                          .set_response_callback(self.receiver).execute()
        self.assertEqual(obj, wa.SUCCESS)

    '''
        assert return value is ERR_CONNECT
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_CONNECT(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(6, "Could not resolve host")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_CONNECT)
        mock_curl_instance.perform.assert_called_once()

    '''
        assert return value is ERR_NETWORK_TRANSFER
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_NETWORK_TRANSFER(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(28, "very low transfer speed.")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_NETWORK_TRANSFER)
        mock_curl_instance.perform.assert_called_once()

    '''
        assert return value is ERR_CA_AUTH
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_CA_AUTH(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(77, "certificate verify error.")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_CA_AUTH)
        mock_curl_instance.perform.assert_called_once()


    '''
        assert return value is ERR_UNKNOWN
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_UNKNOWN(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(20, "Other errors.")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_UNKNOWN)
        mock_curl_instance.perform.assert_called_once()


    '''
        assert return value is ERR_CURLE_HTTP2
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_CURLE_HTTP2(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(16, "A problem was detected in the HTTP2 framing layer")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_CURLE_HTTP2)
        mock_curl_instance.perform.assert_called_once()

    '''
        assert return value is ERR_CURLE_SEND
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_CURLE_SEND(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(55, "Failed sending network data.")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_CURLE_SEND)
        mock_curl_instance.perform.assert_called_once()


    '''
        assert return value is ERR_CURLE_RECV
    '''
    @patch('pycurl.Curl')
    def test_execute_ERR_CURLE_RECV(self, MockCurl):
        mock_curl_instance = MockCurl.return_value
        mock_curl_instance.perform.side_effect = pycurl.error(56, "Failure with receiving network data.")
        headers = [
                'Content-type: video/mp4'
        ]
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        request = wa.GetRequestBuilder()
        request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        request.set_certificate(True, abs_path)
        request.set_response_callback(self.receiver)
        request.set_request_headers(headers)
        request.set_connect_timeout(10)
        request.set_redirection(True)
        obj = request.execute()
        self.assertEqual(obj, wa.ERR_CURLE_RECV)
        mock_curl_instance.perform.assert_called_once()



    #############################################################################################
    #
    #   cancel() cases
    #   
    #############################################################################################
    def test_execute_cancel(self):
        self.request.set_url("https://httpstat.us/200")
        abs_path = os.path.abspath("./wa/plugin/cacert.pem")
        self.request.set_certificate(True, abs_path)
        self.request.set_response_callback(self.receiver)
        
        my_thread = threading.Thread(target=work_thread,args=(self.request, self))
        my_thread.start()

        self.request.cancel()
        my_thread.join()





#############################################################################################
#
#  Definition Test Class: TestRequestBuilderCancel
#       Other cancel cases
#
#############################################################################################
def work_thread_ERR_UNKNOWN(request, self):
    ret = request.execute()
    self.assertIn(ret, [wa.ERR_UNKNOWN, wa.CANCEL, wa.ERR_NETWORK_TRANSFER])
    self.cond.acquire()
    self.cond.notify()
    self.cond.release()

class ReceiverDataForCancel(wa.DataReceiver):
    notify_cond = None
    exec_type = ""
    def receive_data(self, data):
        wa.lp(str(data))
        if self.notify_cond and (len(data) > 1000) and (self.exec_type == "Body"):
            self.notify_cond.acquire()
            self.notify_cond.notify()
            self.notify_cond.release()


    def receive_progress(self, handled_size):
        wa.lp("ReceiverData -> " + str(handled_size))
        if self.notify_cond and (handled_size > 100 * 1024) and (self.exec_type == "Progress"):
            self.notify_cond.acquire()
            self.notify_cond.notify()
            self.notify_cond.release()

    def receive_headers(self, head_item:bytes):
        string_data = head_item.decode('utf-8')
        wa.lp("HeaderItem -> " + string_data)
        if self.notify_cond and (string_data.find("HTTP/1.1") != -1) and (self.exec_type == "Head"):
            self.notify_cond.acquire()
            self.notify_cond.notify()
            self.notify_cond.release()


class TestRequestBuilderCancel(unittest.TestCase):
    def setUp(self):
        self.cond = threading.Condition()
        self.request = wa.GetRequestBuilder()
        self.receiver = ReceiverDataForCancel()
        self.receiver.notify_cond = self.cond

    def tearDown(self):
        pass

    # only call onece
    @classmethod
    def setUpClass(cls):
        cls.request = None
        cls.receiver = None

    @classmethod
    def tearDownClass(cls):
        pass

    def test_execute_cancel_data_response(self):
        #"Body" ,"Head" , "Progress" 
        self.request = wa.GetRequestBuilder()
        self.request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        self.request.set_response_callback(self.receiver)
        self.request.set_redirection(True)
        self.receiver.exec_type = "Body"
        
        my_thread = threading.Thread(target=work_thread_ERR_UNKNOWN,args=(self.request, self))
        my_thread.start()

        self.cond.acquire()
        self.cond.wait()
        self.cond.release()

        self.request.cancel()
        my_thread.join()


    def test_execute_cancel_header_response(self):
        self.request = wa.GetRequestBuilder()
        self.request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        self.request.set_response_callback(self.receiver)
        self.request.set_redirection(True)
        self.receiver.exec_type = "Head"
        
        my_thread = threading.Thread(target=work_thread_ERR_UNKNOWN,args=(self.request, self))
        my_thread.start()

        self.cond.acquire()
        self.cond.wait()
        self.cond.release()

        self.request.cancel()
        my_thread.join()

    def test_execute_cancel_progress_response(self):
        self.request = wa.GetRequestBuilder()
        self.request.set_url("https://sample-videos.com/video321/mp4/720/big_buck_bunny_720p_2mb.mp4")
        self.request.set_response_callback(self.receiver)
        self.request.set_redirection(True)
        self.receiver.exec_type = "Progress"
        
        my_thread = threading.Thread(target=work_thread_ERR_UNKNOWN,args=(self.request, self))
        my_thread.start()

        self.cond.acquire()
        self.cond.wait()
        self.cond.release()

        self.request.cancel()
        my_thread.join()

