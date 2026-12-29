# Toolchain

The IHU runs Windows Embedded Compact 7 on a Renesas R-Car H2 (Cortex-A15), or
on an R-Car H1 (Cortex-A9) in the [IHU 3.0](#ihu-30).
Microsoft's own CE7 compilers are hard to get, so the SDK uses stock LLVM:
`clang` + `lld-link`, with a few small Python post-link tools. Everything runs
on Linux or macOS.

## Compiler flags (from `sdk.mk`)

```
--target=thumbv7-pc-windows-msvc -mcpu=cortex-a15 -mthumb -mfpu=vfpv4-d16
-mno-unaligned-access -fno-vectorize -fno-slp-vectorize -mno-movt
-ffreestanding -fno-builtin -fno-stack-protector -mno-stack-arg-probe -fshort-wchar
```

Why each odd one is there:

| Flag | Reason |
|---|---|
| `-mcpu=cortex-a15` | The A15 has hardware divide, so clang inlines `sdiv/udiv` and needs no `__rt_sdiv` helper (CE's helpers are not exported the same way). |
| `-mno-movt` | The CE7 loader rejects `IMAGE_REL_BASED_ARM_MOV32` relocations. With this flag every absolute address is a plain 32-bit word with a `HIGHLOW` reloc, which CE handles. |
| `-mfpu=vfpv4-d16`, `-mno-unaligned-access`, `-fno-vectorize`, `-fno-slp-vectorize` | No NEON and no unaligned access. Newer QEMU builds (and possibly the real unit) raise alignment faults. |
| `-fshort-wchar` | Windows `wchar_t` is 16 bits. |
| `-mno-stack-arg-probe`, `-fno-stack-protector` | No `__chkstk` / security cookie helpers. |

### IHU 3.0

The flags above are for the Cortex-A15. The Cortex-A9 in the IHU 3.0 has no
`sdiv`/`udiv` and no VFPv4, so a program that uses them stops there. The A15 runs
A9 code, so one build can serve both: see `build.py` and `ihu/toolchain.py` in
[`samples/dim-custom-image`](../samples/dim-custom-image/).

## Link

```
lld-link /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry
         /nodefaultlib /base:0x10000 /merge:.rdata=.data
```

then `tools/ihu-cefix.py` and `tools/ihu-check.py` run on the result.

* **ARM entry point.** The CE7 kernel starts a process's main thread in **ARM
  state** at the entry address. A Thumb entry (odd address) crashes silently right
  after `coredll.dll` and `locale.dll` load. `crt/entry.s` is a 6-word ARM stub
  that calls the Thumb `WinMainCRTStartup`; `ihu-cefix.py` clears the Thumb bit
  that lld puts on the entry address.
* **`/filealign:0x1000`.** The CE loader would not load our images with 0x200.
* **`/merge:.rdata=.data`** keeps the import address table writable.
* `ihu-cefix.py` also sets Machine = THUMB (0x1C2), OS/subsystem version 7.0,
  subsystem WINDOWS_CE_GUI (9), clears DYNAMIC_BASE/NX, and 4-byte-aligns the
  import/export directories (the CE loader faults on misaligned ones).
* `ihu-check.py` fails the build if the image has any relocation other than
  `HIGHLOW`, or imports a compiler helper (`__rt_*`, `__chkstk` ...), and prints
  the import list.

## Imports: why there are thunks

Two clang limits on this target forced a different import scheme:

1. **dllimport is broken with `-mno-movt`.** clang drops the `__imp_` prefix, so
   a `__declspec(dllimport)` call jumps into the IAT itself. The SDK never uses
   dllimport. Instead `tools/ihu-genimports.py` makes a tiny Thumb thunk per
   function: `ldr.w r12,=__imp_X ; ldr.w pc,[r12]`. Thunks live in
   `lib/libihu_<dll>.a`, the import records in `lib/<dll>.lib`.
2. **Float arguments (softfp).** The IHU's DLLs pass `float` arguments in core
   registers (softfp), but clang's Windows target is hard-float only
   (`-mfloat-abi`, `pcs("aapcs")` are ignored). For every import that takes a
   float, the generator emits an integer-only thunk `ihu_x_X` and an inline
   wrapper `ihu_w_X` that bit-casts each float to `unsigned` (`ihu_fbits`). Your
   code just calls `glUniform1f(...)` as normal: the generated header
   `#define`s the name to the wrapper.
   Functions **returning** float from a DLL are not covered yet (none are used).

### Adding an import

Imports come from `spec/*.spec`, which are plain C prototypes under
`@dll NAME`. Add the prototype (check the name against the DLL's export list on
your own unit), then `make libs`. Example:

```
@dll COREDLL.dll
DWORD GetTickCount(void);
```

### C++ (Qt) imports

`tools/ihu-cxximports.py` does the same for MSVC-mangled C++ symbols (see
`runtime/qmlhost/qt.imports`). clang's MSVC ABI mangles like MSVC 2008; note Qt
on the unit is built with `wchar_t` as `unsigned short` (mangled `G`, so
`QString::fromWCharArray(const ushort*, int)` is
`?fromWCharArray@QString@@SA?AV1@PBGH@Z`). Qt 5.1 on CE/ARM uses `qreal = float`,
so Qt methods taking `qreal` hit the softfp issue above: avoid them or add a
wrapper by hand.

## No CRT

There is no C runtime. `crt/crt0.c` gives you `ihu_main()` plus
`memset/memcpy/memmove/memcmp/strlen`; `crt/ihulib.c` gives logging, heap,
file reading and process spawning (see `include/ihu/ihu.h`). Anything else comes
from `coredll.dll` through `spec/coredll.spec`.
