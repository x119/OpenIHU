# OpenIHU SDK - include this from your app's Makefile:
#   IHU_SDK := /path/to/openihu-sdk
#   APP     := hello-tile
#   SRCS    := main.c
#   include $(IHU_SDK)/sdk.mk
# Produces $(APP).exe, a WinCE7 Thumb-2 PE for the Volvo SPA IHU.

IHU_SDK ?= $(dir $(lastword $(MAKEFILE_LIST)))
CC      := clang
AS      := clang
LD      := lld-link
PY      := python3

# Target: Cortex-A15 (R-Car H2), Thumb-2, VFPv4-D16 only.
# -mno-unaligned-access / no NEON / no vectorizer: newer QEMU and the real SoC
#  fault on unaligned or NEON accesses the HMI never makes; keep our code plain.
# /merge:.rdata=.data (link): the CE7 loader writes the import address table
#  in place, so it must sit in a writable section (MSVC puts it in .data too).
# -mno-movt: keeps every absolute address in a literal pool (HIGHLOW relocs),
#  because the CE7 loader does not process ARM_MOV32 relocations.
IHU_CFLAGS := --target=thumbv7-pc-windows-msvc -mcpu=cortex-a15 -mthumb \
  -mfpu=vfpv4-d16 -mno-unaligned-access -fno-vectorize -fno-slp-vectorize \
  -mno-movt -O2 -ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe \
  -fshort-wchar -Wall -Wno-unused-function -MMD -MP -I$(IHU_SDK)/include

IHU_LIBS := $(IHU_SDK)/lib/libihu_coredll.a $(IHU_SDK)/lib/coredll.lib \
            $(IHU_SDK)/lib/libihu_gles2.a $(IHU_SDK)/lib/gles2.lib \
            $(IHU_SDK)/lib/libihu_egl.a $(IHU_SDK)/lib/egl.lib

IHU_CRT := $(IHU_SDK)/crt/crt0.c $(IHU_SDK)/crt/ihulib.c

OBJS := $(patsubst %.cpp,%.o,$(SRCS:.c=.o)) crt0.o ihulib.o entry.o

all: $(APP).exe

# an .exe that fails ihu-cefix or ihu-check must not survive to the next make
.DELETE_ON_ERROR:

%.o: %.c
	$(CC) $(IHU_CFLAGS) $(CFLAGS) -c $< -o $@
%.o: %.cpp
	clang++ $(IHU_CFLAGS) -fno-exceptions -fno-rtti -fno-threadsafe-statics -Werror=global-constructors $(CXXFLAGS) -c $< -o $@
crt0.o: $(IHU_SDK)/crt/crt0.c
	$(CC) $(IHU_CFLAGS) -c $< -o $@
ihulib.o: $(IHU_SDK)/crt/ihulib.c
	$(CC) $(IHU_CFLAGS) -c $< -o $@
entry.o: $(IHU_SDK)/crt/entry.s
	$(CC) --target=thumbv7-pc-windows-msvc -c $< -o $@

$(APP).exe: $(OBJS) $(EXTRA_LIBS) $(IHU_LIBS)
	$(LD) /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry \
	  /nodefaultlib /base:0x10000 /merge:.rdata=.data /out:$@ $(OBJS) $(EXTRA_LIBS) $(IHU_LIBS)
	$(PY) $(IHU_SDK)/tools/ihu-cefix.py $@
	$(PY) $(IHU_SDK)/tools/ihu-check.py $@

clean:
	rm -f $(OBJS) $(OBJS:.o=.d) $(APP).exe

-include $(OBJS:.o=.d)

.PHONY: all clean
