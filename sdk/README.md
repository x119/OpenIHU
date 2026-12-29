# OpenIHU SDK (v0.1, preview)

Build new apps for the Volvo SPA "Sensus" infotainment head unit (IHU: Mitsubishi
PCB-NAVI-A, Renesas R-Car H2 / Cortex-A15, Windows Embedded Compact 7 on ARM).
The IHU 3.0 has an R-Car H1 / Cortex-A9 instead, and programs from the default
build can stop there: see [docs/toolchain.md](docs/toolchain.md#ihu-30).

Volvo has switched off the Sensus connected apps (Local Search, Weather,
Wikilocation, Yelp, Internet Maps). OpenIHU is a community effort to build new
ones that work. This SDK is the starting kit.

**by X119 / OpenIHU, with huge thanks to Saki ([sls13n](https://github.com/sls13n)), whose reverse-engineering work and [sensus-sdk](https://github.com/sls13n/sensus-sdk) this SDK builds on.**

*Not affiliated with or endorsed by Volvo Cars.*

## Two kinds of app

| | **Qt/QML tile app** (recommended) | **Native C app** |
|---|---|---|
| What you write | QML + JavaScript (Qt Quick 2.0) | C, against Win32/CE + OpenGL ES 2.0 |
| Shows up as | its own tile / Applications entry, like the factory Sensus apps | its own full-screen window |
| Launched by | the IHU's app manager (QtArbiter) | the OpenIHU autostart hook |
| Delivered as | a new **APP VBF** with its own part number | files in `\SD2\APL\OpenIHU\` (app-partition VBF) |
| View exe built with | [sensus-sdk](https://github.com/sls13n/sensus-sdk) (MSVC 2008 + Qt 5.1 CE7, device-tested by its author) or this SDK's experimental clang `qmlhost` | this SDK (clang, Linux/macOS) |
| Status | package format verified against a factory app VBF; **install of an OpenIHU VBF on a car not yet confirmed** | **runs in the emulator** (launcher + GLES2 sample); car untested |

Read [docs/qt-apps.md](docs/qt-apps.md) or [docs/native-apps.md](docs/native-apps.md).

## Quick start

Needs: Linux or macOS with `clang`, `lld` (`lld-link`), `llvm-dlltool`,
`llvm-ar`, `llvm-readobj`, `llvm-objcopy`, `python3`, `make`.
(Ubuntu: `apt install clang lld llvm make python3`; macOS: `brew install llvm lld`
and put its `bin` first in `PATH`.)

```sh
make            # builds lib/ (import libs + thunks), the runtime and all samples
```

* `samples/hello-qml/49000001AA.vbf` - a ready-to-flash Qt tile app package.
* `samples/hello-tile/hello-tile.exe` - the native sample (screenshot from the
  emulator: [docs/img/hello-tile-emulator.png](docs/img/hello-tile-emulator.png)).

## Layout

```
include/ihu/      ce.h (Win32/CE subset), egl.h, gles2.h, ihu.h (helpers)
crt/              crt0.c (entry point), ihulib.c (log, files, spawn)
spec/             import specs: coredll / GLES2 / EGL (generated into lib/)
runtime/ihuboot/  OpenIHU launcher started by the autostart hook
runtime/qmlhost/  the QML host exe used as the view process of Qt tile apps
samples/          hello-tile (native GLES2), hello-qml (Qt tile package),
                  dim-custom-image (your own picture on the driver display;
                  built with its own build.py, see its README),
                  internet-requests (HTTP and HTTPS requests from an app;
                  also built with its own build.py)
tools/            ihu-genimports, ihu-cxximports, ihu-cefix, ihu-check,
                  ihu-autostart-patch, ihu-manifest, ihu-vbf
emu/              helpers to try apps in the OpenIHU QEMU emulator
docs/             toolchain, native apps, Qt apps, deployment, system notes
```

## Ground rules

* The SDK contains **no Volvo or Microsoft binaries or headers**. Tools that need
  firmware files (the autostart patch, export lists) run on *your own* copies.
* Everything that touches the car is **at your own risk**. Keep the stock VBFs
  so you can always reflash.
* Only use apps while parked until you know what they do to driver distraction.

## Docs

* [docs/toolchain.md](docs/toolchain.md) - compiler/linker setup, import thunks, the float ABI
* [docs/native-apps.md](docs/native-apps.md) - writing a native C app, the launcher and autostart hook
* [docs/qt-apps.md](docs/qt-apps.md) - Qt/QML tile app packages, manifest, view exe options
* [docs/deployment.md](docs/deployment.md) - APP VBF flashing, native apps via the app-partition VBF, logs on the car
* [docs/system-notes.md](docs/system-notes.md) - boot chain, the HMI, keys, display
* [docs/emulator.md](docs/emulator.md) - trying native apps in the OpenIHU QEMU emulator

## Credits

* **Saki (sls13n)** for [sensus-sdk](https://github.com/sls13n/sensus-sdk), the
  reverse-engineered SPA app runtime that OpenIHU's Qt-app support builds on.
  It is not copied into this SDK: get it from its repository.
* The OpenIHU community.

## Licence

The SDK's own code and docs: MIT (see `LICENSE`). Exceptions:
`samples/dim-custom-image/src/display.c` is GPL 3.0, see that sample's README.
`samples/internet-requests` includes BearSSL (MIT, Thomas Pornin) and Mozilla's
certificate list (MPL 2.0), see its `licenses` folder.
Volvo, Qt and Microsoft names belong to their owners. sensus-sdk has its own terms.
