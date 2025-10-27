import threading
import syslog
import textwrap
import inspect
import platform

import ctypes
import re
from ext_capi import clock_gettime, timespec_t, CLOCK_MONOTONIC_RAW

syslogout = (platform.machine() == "armv7l")

if syslogout == False:
    plock = threading.Lock()
    
def get_monotonic_time():
    t = timespec_t()
    if clock_gettime(CLOCK_MONOTONIC_RAW, ctypes.pointer(t)) == 0:
        return (t.tv_sec, t.tv_nsec)
    else:
        return (999, 999999999)

# log print
def lp(a, b = None, color="\033[0m", frameno=1):
    (sec, nsec) = get_monotonic_time()
    prefix = "[%10.3f] "%(sec + nsec/1000000000.0)

    if type(a) == str:
        a = a

    if b == None:
        content = str(a)
    else :
        content = str(a) % b
    
    if syslogout == True:
        for line in textwrap.wrap(content,128):
            syslog.syslog(prefix+line)
    else :
        plock.acquire()
        print((color + prefix + content + "\033[0m"))
        plock.release()

# error print
def ep(a, b = None):
    lp(a, b, "\033[31m", 2)

# log print filter(set_properties msg)
def lp_filter_set_properties_msg(a, b = None, color="\033[0m", frameno=1):
    log_filters = ["Security.Credential#wa",
                   "Security.Credential#cam",
                   "Security.Credential#gossid.value",
                   "Security.Credential#prefssid.value",
                   "Security.Credential#ccm",
                   "Security.Credential#ftp_preset",
                   "Network.Service.Upload.Credential",
                   "wa.default_server_setting_ccm0",
                   "wa.Security.Credential",
                   "System.Network.Privatekey",
                   "Security.Set.Firmware.Obfuscatedkey"
                   ]

    (sec, nsec) = get_monotonic_time()
    prefix = "[%10.3f] "%(sec + nsec/1000000000.0)

    if b == None:
        content = str(a)
    else :
        content = str(a) % b

    for log_filter in log_filters:
        content = re.sub(log_filter + "([^']*)" + "': '[^']*'", log_filter + "\\1" + "': '*****'", content)

    if syslogout == True:
        for line in textwrap.wrap(content,128):
            syslog.syslog(prefix+line)
    else :
        plock.acquire()
        print((color + prefix + content + "\033[0m"))
        plock.release()

# log print filter(__start_ovpn_proc msg)
def lp_filter___start_ovpn_proc_msg(a, b = None, color="\033[0m", frameno=1):
    log_filters = ["user_name",
                   "password"
                   ]

    (sec, nsec) = get_monotonic_time()
    prefix = "[%10.3f] "%(sec + nsec/1000000000.0)

    if b == None:
        content = str(a)
    else :
        content = str(a) % b

    for log_filter in log_filters:
        content = re.sub(log_filter + "\": \"[^\"]*\"", log_filter + "\": \"*****\"", content)

    if syslogout == True:
        for line in textwrap.wrap(content,128):
            syslog.syslog(prefix+line)
    else :
        plock.acquire()
        print((color + prefix + content + "\033[0m"))
        plock.release()

# error print filter(base.py:__init__ upload_setting, transfar_setting)
def ep_filter_base__init__setting(a, b = None):
    log_filters = ["ftp_user_name",
                   "ftp_password"
                   ]

    if b == None:
        content = str(a)
    else :
        content = str(a) % b

    for log_filter in log_filters:
        content = re.sub(log_filter + "': '[^']*'", log_filter + "': '*****'", content)
    
    lp(content, b, "\033[31m", 2)

# log print filter(__event_handler_thread msg)
def lp_filter__event_handler_thread_msg(a, b = None, color="\033[0m", frameno=1):
    log_filter = "key"

    (sec, nsec) = get_monotonic_time()
    prefix = "[%10.3f] "%(sec + nsec/1000000000.0)

    if b == None:
        content = str(a)
    else :
        content = str(a) % b

    content = re.sub(log_filter + "\": \"[^\"]*\"", log_filter + "\": \"*****\"", content)

    if syslogout == True:
        for line in textwrap.wrap(content,128):
            syslog.syslog(prefix+line)
    else :
        plock.acquire()
        print((color + prefix + content + "\033[0m"))
        plock.release()



