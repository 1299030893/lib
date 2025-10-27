# -*- coding: utf-8 -*-

import re
from enum import Enum
from string import *
from wa.log import lp

""" @brief 
        url legal check pattern.
        ((([a-zA-Z0-9]+\.)+[a-zA-Z]{2,})
        ((([a-zA-Z0-9-]+\.)*[a-zA-Z0-9-]+\.[a-zA-Z]{2,})
        ((([a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z]{2,})
"""

url_pattern = re.compile(
    r'^(https?://)'
    r'((([a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?\.)+[a-zA-Z]{2,})'
    r'|'
    r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
    r'|'
    r'(localhost))'
    r'(:\d{1,5})?'          
    r'(/[\w\-./#?%&=]*)?'
    r'$', re.IGNORECASE)
    
def is_valid_http_url(url:str):
    """ @brief 
            Verify the legality of url.        
    
        @param 
            url:str   True/False

        @return 
            True/False   If url is legal then return True, otherwise return False
    """
    match = url_pattern.match(url)
    lp(match)
    if match:
        #doman = match.group(3)
        ip_address = match.group(6)
        lp("ip_address: " + str(ip_address))
        if ip_address:
            octets = ip_address.split('.')
            for octet in octets:
                stroctet = str(octet)
                if stroctet.startswith('0') and len(stroctet) > 1:
                    return False
                if not (0 <= int(octet) <= 255):
                    return False
        return True
    return False


