#
# Copyright (c) 2013 Sony Corporation.
# All rights reserved.
#
# Yoshihiko Ikenaga <Yoshihiko.Ikenaga@jp.sony.com>
# Shinji Takae <Shinji.Takae@jp.sony.com>
#

##################################################
# Default build configurations
##################################################

RELEASE_BUILD?= n

##################################################
# General definitions
##################################################

CC= $(CROSS_PREFIX)gcc
LINK= $(CC)

O= o
A= a
SO= so

##################################################
# Build flags
##################################################

#
# General build flags
#
CFLAGS+= -Wall
CFLAGS+= -Werror
CFLAGS+= -fno-common
CFLAGS+= -fno-strict-aliasing
CFLAGS+= -Wformat=2
CFLAGS+= -O2

ifeq ($(RELEASE_BUILD),y)
CPPFLAGS+= -DNDEBUG=1
else
CFLAGS+= -g
endif

# required to compile pthread related functions
CPPFLAGS+= -D_GNU_SOURCE
        
##################################################
# Common function
##################################################
makedep=	$(CC) $(CPPFLAGS) $(CFLAGS) $(INCLUDES) -M $(2) > $(1).$$$$; \
	sed 's,\($*\)\.o[ :]*,\1.o $(1) : ,g' < $(1).$$$$ > $(1); \
	rm -f $@.$$$$
