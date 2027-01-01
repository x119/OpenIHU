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

# Target: Cortex-A9 (R-Car H1, IHU 3.0), Thumb-2, VFPv3-D16 only. The Cortex-A15
#  (R-Car H2, IHU 3.1 and 3.2) runs that too, but not the other way round: the A9
#  has no sdiv/udiv (crt/divide.s does it) and no fused multiply-add (VFPv4), and
#  a program with one ends there.
# -mno-unaligned-access / no NEON / no vectorizer: newer QEMU and the real SoC
#  fault on unaligned or NEON accesses the HMI never makes; keep our code plain.
# /merge:.rdata=.data (link): the CE7 loader writes the import address table
#  in place, so it must sit in a writable section (MSVC puts it in .data too).
# -mno-movt: keeps every absolute address in a literal pool (HIGHLOW relocs),
#  because the CE7 loader does not process ARM_MOV32 relocations.
IHU_CFLAGS := --target=thumbv7-pc-windows-msvc -mcpu=cortex-a9 -mthumb \
  -mfpu=vfpv3-d16 -mno-unaligned-access -fno-vectorize -fno-slp-vectorize \
  -mno-movt -O2 -ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe \
  -fshort-wchar -Wall -Wno-unused-function -I$(IHU_SDK)/include

IHU_LIBS := $(IHU_SDK)/lib/libihu_coredll.a $(IHU_SDK)/lib/coredll.lib \
            $(IHU_SDK)/lib/libihu_gles2.a $(IHU_SDK)/lib/gles2.lib \
            $(IHU_SDK)/lib/libihu_egl.a $(IHU_SDK)/lib/egl.lib

IHU_CRT := $(IHU_SDK)/crt/crt0.c $(IHU_SDK)/crt/ihulib.c

OBJS := $(patsubst %.cpp,%.o,$(SRCS:.c=.o)) crt0.o ihulib.o entry.o divide.o

all: $(APP).exe

%.o: %.c
	$(CC) $(IHU_CFLAGS) $(CFLAGS) -c $< -o $@
%.o: %.cpp
	clang++ $(IHU_CFLAGS) -fno-exceptions -fno-rtti -fno-threadsafe-statics $(CXXFLAGS) -c $< -o $@
crt0.o: $(IHU_SDK)/crt/crt0.c
	$(CC) $(IHU_CFLAGS) -c $< -o $@
ihulib.o: $(IHU_SDK)/crt/ihulib.c
	$(CC) $(IHU_CFLAGS) -c $< -o $@
entry.o: $(IHU_SDK)/crt/entry.s
	$(CC) --target=thumbv7-pc-windows-msvc -c $< -o $@
divide.o: $(IHU_SDK)/crt/divide.s
	$(CC) --target=thumbv7-pc-windows-msvc -c $< -o $@

$(APP).exe: $(OBJS)
	$(LD) /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry \
	  /nodefaultlib /base:0x10000 /merge:.rdata=.data /out:$@ $(OBJS) $(EXTRA_LIBS) $(IHU_LIBS)
	$(PY) $(IHU_SDK)/tools/ihu-cefix.py $@
	$(PY) $(IHU_SDK)/tools/ihu-check.py $@

clean:
	rm -f $(OBJS) $(APP).exe

.PHONY: all clean
