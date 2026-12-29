# Display Sample

**How to put your own picture on the driver display (DIM) of a Volvo Sensus car, from an ordinary app.** A small sample for developers: four buttons, three test pictures and one video. No firmware is patched and no setting of the car is changed.

![The app: four tiles, Grid, Colours, White and Bad Apple](docs/app.png)

Tap a tile and it appears on the driver display, where the car's navigation map normally is. Tap it again and the car's map comes back.

> [!CAUTION]
> **Use it at your own risk.** This is a sample for developers, not a finished app.

## What works, and what does not

| | |
|---|---|
| **You can** | fill the map area of the 12.3-inch driver display, 640 x 480 pixels, with anything you draw, including moving pictures |
| **You cannot** | draw over the dials or make the map area larger. The head unit only sends this one 640 x 480 picture; everything around it appears to be drawn by the driver display's own computer |
| **Head unit** | IHU 3.0, and IHU 3.1 and 3.2. They are not the same inside: see [Which head unit](#which-head-unit-one-size-does-not-fit-all) |
| **8-inch driver display** | not supported, it shows no map. The app says so and does nothing |

**Tested so far:** an earlier version (0.1.0) showed its test pictures in one car with an IHU 3.2, and the car's map came back each time. Version 1.0.1 and the video have not been in a car yet.

**No version of this app has been in a car with an IHU 3.0 or 3.1.** What it needs to know about the 3.0 was read from the firmware. In an ARM emulator the finished program was also run against the graphics library and display driver out of the firmware of both units, and there the right registers of the display hardware were written and put back. That says nothing about how fast it is, or what the driver display makes of the picture.

## Which head unit: one size does not fit all

"IHU" is not one computer. The **IHU 3.1 and 3.2 are the same** for an app like this one; the **IHU 3.0 is an older one** with another processor and another display driver. Something that works on one can fail on the other, or keep the unit from working properly.

| | IHU 3.0 | IHU 3.1 and 3.2 |
|---|---|---|
| Chip | Renesas R-Car H1 | Renesas R-Car H2 |
| Processor | Cortex-A9 | Cortex-A15 |
| Graphics | PowerVR SGX | PowerVR RGX |
| Display driver | 11.37 | 11.103 |
| Registers with the map's addresses | `0x1B4`, `0x1B5` | `0x1B6`, `0x1B7` |
| Register with the order of the planes | `0x274` | `0x27D` |

The right column was read from an IHU 3.2. For your own app this means:

- **Build for the Cortex-A9.** The Cortex-A15 runs that too, but not the other way round: it has instructions, such as whole-number division, that end a program on an IHU 3.0. `build.py` does this, so one VBF is enough for all three.
- **Never copy register numbers from one unit to the other.** On an IHU 3.0, `0x1B6` exists but is a different register.
- **An IHU 3.0 can only support one hardware video stream.** Do not plan on decoding a second one in hardware beside it. The video in this app does not use one: the processor unpacks it.

## Try it

1. [Build](#build) the VBF and copy it to the root of a USB stick formatted as FAT32, with no other `.vbf` file on it.
2. Plug the stick into the car. The car offers a **Gracenote** update: that is this app, under a part number the car already knows. Install it.
3. When it has finished, leave the stick in, lock the car and leave it for 4 to 5 minutes. Then **Display Sample** is among the car's apps.
4. Park, set the driver display to its **Map** view, and close Android Auto.
5. Open the app and tap a tile.

| Tile | What it is for |
|---|---|
| Grid | shows which part of the 640 x 480 you can really see: white numbers are x, yellow are y |
| Colours | colour order, grey steps, and the darkest greys |
| White | the outline of the visible area |
| Bad Apple | moving pictures: 3:39 at 30 a second, no sound |

The car's map also comes back when the video ends, when the car drives off, and when you leave the app or switch it to full screen.

## How it works

The navigation draws its map into two buffers in video memory. The display hardware shows them as **plane 2** on its second output, which goes to the driver display. Two registers hold the addresses of those buffers. Point them at your own memory, and your picture is shown instead:

```
                       plane 2's two registers
 navigation's buffers  ─────────╳
                                 ├──► plane 2 ──► second output ──► driver display
 your buffers          ─────────┘
```

The navigation keeps drawing into its own buffers, unseen. That is why its map is there again as soon as the old addresses are back.

All of this is in [`src/display.c`](src/display.c), in this order:

| Step | How | Function |
|---|---|---|
| 1. Check the display | `AppSettingLib.dll` says which driver display the car has: 1 is the 8-inch one | `kind` |
| 2. Open the driver | `CreateFileW(L"DTD1:")`, then the version check | `driver_open` |
| 3. Find the car's buffers | `NPrimarySurface::Open(1, 0)` in `GraphicsLib.dll` gives the navigation's surface. It must be plane 2, 640 x 480, with two valid addresses | `cars_own` |
| 4. Compare | the two registers must hold exactly those addresses. If not, another app has the display: stop | `open_it` |
| 5. Get two buffers | `NGFX_CreatePixmapSurface` reserves video memory, `NUGMAccess::Open` makes it writable for the program | `open_it` |
| 6. Leave a note | the car's addresses and yours are written to `display.own` on the disk, **before** anything is changed | `open_it` |
| 7. Show | copy the picture into the buffer that is not on show, then write its address to both registers in one call | `display_put` |
| 8. Put back | write the car's addresses, wait 60 ms, and only then free your memory | `display_close` |

### The driver, in numbers

`DeviceIoControl` on `DTD1:`

| Code | Does | Input |
|---|---|---|
| `0x12090003` | checks the version | the text `L"11.103"` or `L"11.37"`, with its closing zero; the call fails if the driver is another |
| `0x8000000C` | reads a register | its number (32 bits); 32 bits come back |
| `0x80000008` | writes registers | how many, then number, value and mask (`0xFFFFFFFF`) for each |

| Register | IHU 3.0 | IHU 3.1 and 3.2 | Holds |
|---|---|---|---|
| P2DSA0R, P2DSA1R | `0x1B4`, `0x1B5` | `0x1B6`, `0x1B7` | the addresses of plane 2's two buffers |
| DS2PR | `0x274` | `0x27D` | the planes on the second output. `(value & 0xF0) == 0x20`: the map plane is showing. The app only reads this one |

The numbers are the driver's own, not addresses from the chip's manual, and [they differ between the units](#which-head-unit-one-size-does-not-fit-all). The calls themselves are the same on both. If the navigation has hidden its plane, the app shows it with `NPrimarySurface::Show(-1)`, after its own picture is in place.

### The picture

- 640 x 480, 32 bits per pixel, `0xFFRRGGBB`, rows of 2560 bytes.
- The dials cover part of it. In one car (IHU 3.0, the standard theme) photos showed about 80 pixels covered on the left and right, 44 at the top and 72 at the bottom. That leaves **about 480 x 364 in the middle** for anything that must be readable. Other themes may differ: check with *Grid*.
- Video memory is slow to write in small pieces. Draw in normal memory first (`display_sheet`), then copy whole rows. The app copies only the rows that changed.

## Always give the display back

**The registers keep their values when your program ends.** If you do not restore them, the driver display keeps your last picture, or shows whatever is written to that memory next. Whatever else you change, keep these:

| When | What brings the car's map back |
|---|---|
| The picture is taken off, or the video ends | `display_close` |
| The user leaves the app | the same, asked for in `onWill` in `shell.cpp`: the unit may end the app after that |
| The car drives | the speed listener in `show.c` |
| The program crashes | the exception handler in `main.cpp` calls `display_crash` |
| The program is killed | `display_repair` at the next start, using `display.own` |
| The car takes its display back | the app takes it again up to three times, then gives up |

If all else fails, restarting the head unit lets the car set up its display anew.

## Use it in your own app

The easiest way is to start from this project: change `src/show.c` and `qml/main.qml`, and leave `src/display.c` alone. In `app.conf`, give your app its own `PackageID`, `PartNumber`, `ApplicationName` and `ViewProcess`: two apps with one ID replace each other.

This is all it takes to show something:

```c
#include "sample.h"

static volatile int wanted = 1;             /* your UI sets this to 0 to take the picture off */

static DWORD red_thread(void *unused)       /* everything on one thread of its own, not the UI thread */
{
  (void)unused;
  display_repair();                         /* once per start: cleans up after a run that was killed */
  for (int i = 0; i < W * H; i++) display_sheet[i] = 0xFFC00000u;      /* 0xFFRRGGBB */
  display_changed(0, H);                    /* all rows are new */
  while (wanted && display_put()) Sleep(100);
  display_close();                          /* the car's map is back */
  if (display_note) LOG("[red] %s", display_note);
  return 0;
}
```

| Function | Does |
|---|---|
| `display_sheet` | the 640 x 480 picture you draw into |
| `display_changed(row, rows)` | says which rows are new |
| `display_put()` | shows the sheet; the first call takes the display. Returns 0 if that fails, with everything put back and the reason in `display_note` |
| `display_close()` | gives the display back |
| `display_repair()` | call once at every start |
| `display_crash()` | call from your exception handler. The only one that may run on another thread |

- **Keep calling `display_put` while your picture is up**, even if nothing changes. That is how the app notices that the car has taken its display back. A call with nothing new writes nothing.
- **For moving pictures**, draw, mark the changed rows and call it again. It waits by itself so that a buffer still on show is not overwritten (20 ms between two pictures).

To move only `display.c` into another project, take `sample.h` with it and provide `g_data`, `dll_load`, `dll_function` and `keep` (all in `src/main.cpp`), the `ihu_` helpers in the SDK's `crt/ihulib.c`, and the import of `DeviceIoControl` (`ihu/coredll_more.spec`).

## Build

On a PC with Python 3.9 or later. zig brings the compiler, so no Volvo or Microsoft files are needed.

From this folder, `sdk/samples/dim-custom-image`. It is not part of the SDK's `make`, as it brings its own compiler.

```
pip install ziglang "unicorn>=2" PySide6-Essentials pillow numpy

python build.py package       build/pkg: the app's folder
python tests/emulate.py       runs that program in an ARM emulator (after "package")
python tests/screen.py        taps through the app's screen
python tools/preview.py       the app's screen in a window; H switches between half and full screen
python build.py car <XX>      build/car/*.vbf for a USB stick
```

`<XX>` is two capital letters. The unit skips a file whose letters it already has, so use new ones each time; `python build.py` without arguments says more.

The emulator tests run the real program file on both processors, against a stand-in for each unit's display driver, which rejects every write that the app must not make. They cover crashes, killed runs, another app on the display, a different driver version and more. They cannot show that a real car answers in the same way.

### Your own pictures and video

- **Pictures:** replace the PNG files in `qml/pictures`. They must be RGB without transparency, exactly 640 x 480.
- **Video:** `python tools/make-video.py VIDEO qml/pictures/apple.vid` (needs ffmpeg). The format is made for silhouettes: 320 x 240 in four greys, shown at double size. The script describes the file.

## What is where

| | |
|---|---|
| [`src/display.c`](src/display.c) | taking the driver display and giving it back: **the part to read** |
| [`src/show.c`](src/show.c) | what was tapped, playing the video, and whether the car drives |
| `src/sample.h` | what these files share |
| `src/main.cpp` | the program's start, and the crash handler |
| `src/shell.cpp` | the app's window and tile on the centre screen |
| `qml/` | the app's screen, the pictures and the video |
| `ihu/` | the build with zig, which uses the SDK's `crt`, `include`, `spec` and `tools` |
| `tests/`, `tools/` | the tests; making the pictures, video, icons and VBF |

## Licence

[MIT](LICENSE), like the rest of the SDK. Two things are not covered by it:

- `src/display.c` is under the [GPL 3.0](licenses/GPL-3.0.txt); the top of the file says why. A program that contains it has to follow the GPL when you share it.
- The Bad Apple!! video belongs to its makers.

## Disclaimer

This is an independent community project. It is not affiliated with, authorised, sponsored or endorsed by Volvo Car Corporation, AB Volvo, or any of their parent companies, subsidiaries, affiliates, brands, dealers or suppliers. All product names, trademarks and logos belong to their respective owners and are used only to say what this project works with. No Volvo software or firmware is included.
