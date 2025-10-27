import ctypes

# libc

POSIX_FADV_NORMAL = 0
POSIX_FADV_RANDOM = 1
POSIX_FADV_SEQUENTIAL = 2
POSIX_FADV_WILLNEED = 3
POSIX_FADV_DONTNEED = 4
POSIX_FADV_NOREUSE = 5

libc = ctypes.CDLL("libc.so.6")

def posix_fadvise(fd, offs, length, advise):
    return libc._posix_fadvise(fd, ctypes.c_uint64(offs), ctypes.c_uint64(length), advise)

def res_init():
    libc.__res_init()

# librt

CLOCK_MONOTONIC_RAW = 4 # see <linux/time.h>

class timespec_t(ctypes.Structure):
    _fields_ = [
        ('tv_sec', ctypes.c_long),
        ('tv_nsec', ctypes.c_long)
    ]

librt = ctypes.CDLL('librt.so.1')
clock_gettime = librt.clock_gettime
clock_gettime.argtypes = [ctypes.c_int, ctypes.POINTER(timespec_t)]


