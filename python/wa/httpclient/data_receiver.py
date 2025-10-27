# -*- coding: utf-8 -*-
from abc import ABC, abstractmethod



class DataReceiver(ABC):
    """ 
    @class 
        DataReceiver

    @brief 
        DataReceiver is a class inherited by subclasses defined by the caller and mainly provides the following methods:
            @abstractmethod
            def receive_data(self, data:bytes):
                pass

            def receive_progress(self, handled_size:int):
                pass

            def receive_headers(self, head_item:bytes):
                pass
        
        receive_data()
            Overwriting the receive_data() method in the subclass is mandatory. 
            This method is a callback function that handles response data received from the web server.

            The callback function is invoked repeatedly as data is received, allowing you to process or store the data in real-time.

        receive_headers()
            Overwriting the receive_headers() method in the subclass is optional. 
            This method is a callback function that handles HTTP response headers received from the web server.

            This function is called each time a chunk of header data is received, 
            allowing you to process or store the headers separately from the response body.
            And if you want to get HTTP response code, you should implement this method and parse response headers to get it.
            
        receive_progress()
            Overwriting the receive_progress() method in the subclass is optional. 
            This method is a callback function that allows you to monitor the progress of a file data transfer.

            This method is invoked periodically during the data transfer. This is especially useful when downloading 
            or uploading large files, as it enables you to track the progress of the operation.

    @example
        import threading
        import wa
        import os
        import time

        class receiver(wa.DataReceiver):
            is_saved = False
            download_path = ""
            download_file_size = 0

            def receive_data(self, data):
                if self.is_saved:
                    with open(self.download_path, 'ab') as f:
                        f.write(data)
                else:
                    # Print the data to console. If user want to save the data
                    # need to append response data into a buffer. After receive_data() finished 
                    # user can get all data from buffer.
                    wa.lp(data.decode("utf-8"))
            
            def receive_progress(self, handled_size:int):
                wa.lp("ReceiveBody size: -> " + str(handled_size))
                self.download_file_size = handled_size
                pass

            def receive_headers(self, head_item:bytes):
                wa.lp("HeaderItem -> " + head_item.decode('utf-8'))
                # Remove old file
                if os.path.exists(self.download_path):
                    os.remove(self.download_path)
                    wa.lp("file has been removed.")


        def Download_file_example_without_SSL():
            receive = receiver()
            receive.is_saved = True
            file_name = "big_buck_bunny_720p_2mb.mp4"
            receive.download_path = os.path.abspath("./all_case/"+file_name)
            request = wa.GetRequestBuilder()
            request.set_url("https://sample-videos.com/video321/mp4/720/" + file_name)
            request.set_response_callback(receive)
            request.set_connect_timeout(30)
            ret = request.execute()
            wa.lp("Download a file. Result =" + str(ret))

    if __name__ == '__main__':
        Download_file_example_without_SSL()

    More examples please refer to all_case/get_request_builder_examples.py
    """
    @abstractmethod
    def receive_data(self, data:bytes):
        pass

    def receive_progress(self, handled_size:int):
        pass

    def receive_headers(self, head_item:bytes):
        pass