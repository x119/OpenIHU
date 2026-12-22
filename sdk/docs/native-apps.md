# Native C apps

A native app is a plain WinCE7 GUI program written in C (or C++ without
exceptions/RTTI). It talks to the OS through `coredll.dll` and draws with the
unit's PowerVR OpenGL ES 2.0 driver (`libEGL.dll` + `libGLESv2.dll`).

Use this route for things QML can't do: games, custom renderers, background
helpers, or anything that needs raw Win32/CE APIs.

## Hello tile

```sh
make -C samples/hello-tile
```

`samples/hello-tile/main.c` is a complete app (~300 lines):

* creates a `WS_POPUP` + `WS_EX_TOPMOST` window covering the screen,
* binds an EGL window surface (RGB565, ES2 context) to it,
* draws a tile, a tap counter and a close button with two small shaders and a
  built-in 5x7 bitmap font,
* handles `WM_LBUTTONDOWN` (touch) and quits on the X.

A minimal app looks like this:

```c
#include <ihu/ihu.h>

int ihu_main(void)
{
  ihu_log(L"[myapp] hello from OpenIHU, tick %u", GetTickCount());
  return 0;
}
```

with a Makefile of three lines:

```make
IHU_SDK := ../..
APP     := myapp
SRCS    := main.c
include $(IHU_SDK)/sdk.mk
```

## Things to know

* **Entry.** Write `ihu_main()`. `crt0` sets `ihu_instance` and `ihu_cmdline`.
* **Logging.** `ihu_log()` understands `%s` (wide string), `%d %u %x`. It goes
  to `OutputDebugStringW`, which is the serial console in the emulator. Call
  `ihu_log_to_file(L"\\SD2\\APL\\OpenIHU\\myapp.log")` to also keep a file on
  the unit (useful on the car, where there is no console).
* **Screen.** The centre display is portrait. The GL surface on the unit is
  768 x 1024. GWES (the window manager) may report a different screen size, so
  map touch coordinates from the screen to your surface (see `hello-tile`).
* **Sharing the screen.** The HMI (HMIManager) keeps drawing underneath. A
  topmost window covers it but does not stop it; hardware keys still go to the
  HMI. Quit cleanly so the user gets their screen back.
* **Strings** are UTF-16 (`L"..."`). `-fshort-wchar` makes `wchar_t` 16 bits.
* **No CRT.** See [toolchain.md](toolchain.md). Add any coredll function you
  need to `spec/coredll.spec`.
* **Floats to DLLs** are handled by the generated wrappers. Don't call DLL
  functions through your own pointers with float arguments.
* **Memory.** The unit is busy (HMI, navigation, media). Keep allocations modest.

## How a native app gets started

The IHU starts only the programs in its built-in app table, so a native app
needs a launcher:

1. `runtime/ihuboot/ihuboot.exe` reads `\SD2\APL\OpenIHU\autostart.txt` and
   starts each program listed:
   ```
   # comment
   wait 20
   \SD2\APL\OpenIHU\hello-tile.exe
   ```
2. `ihuboot.exe` itself is started by the **autostart hook**:
   `tools/ihu-autostart-patch.py` patches a copy of one of the unit's own
   `\SD2\APL` programs (from *your* unit) so that, at start-up, it creates a
   thread that waits `--delay` seconds and then runs `--launch` (default
   `\SD2\APL\OpenIHU\ihuboot.exe`). The original program then carries on as
   normal.
   ```sh
   python3 tools/ihu-autostart-patch.py --delay 30 TOM.exe TOM.exe.patched
   ```
   The patch adds one section (`.oihu`) and one extra import of
   `CreateThread`/`Sleep`/`CreateProcessW` from `coredll.dll`. The program's own
   code and data stay the same; `.reloc` moves up behind the new section. Pick
   a program that starts on every boot and is not safety-related. Keep the stock
   file to roll back.

Status (emulator): the full chain works. A hooked `TOM.exe` starts as normal,
its hook thread launches `ihuboot.exe` after the delay, and ihuboot starts
`hello-tile.exe`, which opens its window and EGL surface and draws. Nothing
native has been run on a car yet.

See [deployment.md](deployment.md) for getting the files onto the unit.
