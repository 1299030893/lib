#
# Copyright (c) 2013 Sony Corporation.
# All rights reserved.
#


##################################################
# Include Global Settings
##################################################
include ./Makefile.inc
BUILD_DIR = ./build/
TRUNK_PATH   :=../../../../Corsica_adv/trunk

ROOTFS := $(TRUNK_PATH)/target/rfs_814x
TARGET_WA_DIR:=$(ROOTFS)/opt/wa

##################################################
# Compiler
##################################################
CC           := ${TRUNK_PATH}/ti_tools/cgt_a8/arm-2010.09/bin/arm-none-linux-gnueabi-gcc

##################################################
# Build settings
##################################################
vpath %.c $(SRC_DIR)

##################################################
# Source files
##################################################
SOURCES=stm_cmdexecute.c
EXECUTABLE=libSTMcmdexecute.so


##################################################
# Include files
##################################################
INCLUDES:=

##################################################
# config options
##################################################
CFLAGS=-fpic -Wall -I$(EZSDK)/linux_devkit/arm-none-linux-gnueabi/usr/include/ -I.
LDFLAGS=-shared
OBJECTS=$(SOURCES:%.c=$(BUILD_DIR)%.o)
DEPENDS=$(SOURCES:%.c=$(BUILD_DIR)%.d)

##################################################
# Target 
##################################################
TARGET=			$(BUILD_DIR)$(EXECUTABLE)

##################################################
# Rules
##################################################

all: $(SOURCES) $(TARGET) $(OUTPUT)

$(TARGET): $(OBJECTS) 
	$(CC) $(LDFLAGS) $(OBJECTS) -o $@

$(BUILD_DIR)%.o: %.c
	$(CC) $(CFLAGS) $(INCLUDES) -c $< -o $@


# -include $(DEPENDS)

# $(BUILD_DIR)%.d: %.c
#	$(call makedep, $@, $<)

clean:
	$(RM) -rf $(TARGET) $(OBJECTS) $(DEPENDS)

install:
	install ${TARGET} $(TARGET_WA_DIR)/usr/local/lib/
