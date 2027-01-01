# Qt/QML tile apps

This is how the factory Sensus apps (Spotify, Weather, Yelp ...) are built, and
the route to a **real tile** on the home screen and Applications page.

## What an app package is

An app is a zip delivered inside an `APP` VBF. The IHU's app manager
(`QtArbiter.exe`) unpacks it to `\HDD3\Qt\0x<PackageID>\app` (plus a writable
`data` folder), adds the tile, and starts the app's *view process* when the tile
is opened.

The zip holds:

| File | What |
|---|---|
| `ManifestFile.ini` | package settings (below) |
| `<View>.exe` | the view process: a Qt 5.1 C++ program that shows `qml/main.qml` |
| `qml/main.qml` + your QML/JS | the app itself |
| `SpaComponents/` | Volvo's QML component set, used by the factory apps (not in this SDK; copy it from a package on your own unit if you use it) |
| `app_pane.png` 84x84, `icon.png` 84x84, `mini.png` 80x80, `tile_icon.png` 176x176 | icons |
| `languages/` | optional Qt `.qm` translations |

### ManifestFile.ini

UTF-16LE with BOM, CR CR LF line ends (that's what the factory packages use;
plain ASCII is also reported to work). `tools/ihu-manifest.py` writes it from a
short `app.conf`:

```ini
PackageID       = 0x4F490001     ; unique per app
PartNumber      = 49000001AA     ; 8 digits + 2 letters; also the VBF part number
ApplicationName = Hello Tile
Category        = 3              ; 0 navigation, 1 media, 2 telephony, 3 other
ViewProcess     = HelloTile.exe
Version         = 100
MemoryKB        = 10240
AudioPriority   = 1
MaximizedTile   = 1
```

Keys in the real file: `FormatVersion=4`, `PackageID`, `PartNumber`,
`QtVersionRequirement=511`, `ApplicationCategory`, `EnableMaximizedTile`,
`AudioOutputPriority`, `ApplicationVersion`, `UseApplicationMemory`,
`IconPath`, `IconPathOTA`, `IconPathMinimized`, optional
`ServiceProcessName1..4`, `ViewProcessName`, `ApplicationName`, one
`[ApplicationName<LANG>]` section per language, and `[Framework] AppIcon`.

**Pick unique IDs.** OpenIHU suggests PackageIDs `0x4F49xxxx` ("OI") and part
numbers `49xxxxxxAA`. Ask on the OpenIHU channels before you publish one, so two
apps don't collide. Never reuse a factory app's IDs.

## The view process: two options

The view exe must do more than show QML: the HMI expects it to answer its
widget-state messages (minimise, maximise, full screen) through
`IVIExtension.dll` (`QIVIBuiltInSystemUI`: `notifyWillSetWidgetState` /
`reportDidSetWidgetStateCompleted`). An app that doesn't answer may hang on a
spinner or be killed.

### A. sensus-sdk (recommended today)

[sls13n/sensus-sdk](https://github.com/sls13n/sensus-sdk) by **sls13n** is a
reverse-engineered SPA runtime (`SpaApplicationViewer`, the HMI shell bridge
with the widget-state handshake, Framework/Settings objects) plus an
`IVIExtension` import library and examples. Its HelloWorld example is
**tested on a real unit by its author**. OpenIHU builds its Qt-app support on it,
with thanks to sls13n.

It builds on Windows with Visual Studio 2008 and a Qt 5.1 SDK for WinCE7 ARM
(qmake). See its `docs/` and `examples/`. Put the build output in a package
folder and turn it into a VBF with this SDK's packer:

```
pkg/
  ManifestFile.ini      (ihu-manifest.py, or the example's own)
  HelloWorld.exe
  qml/ ...  SpaComponents/ ...  languages/ ...  *.png
```
```sh
python3 tools/ihu-vbf.py pack pkg 49000002AA.vbf
```

`ihu-vbf.py` reads `PackageID` and `PartNumber` from the manifest (UTF-16 or
ASCII) and writes the VBF.

### B. OpenIHU qmlhost (clang, experimental)

`runtime/qmlhost/` is a tiny view exe built with this SDK's clang toolchain (no
Windows, no Qt SDK needed). It creates a `QGuiApplication` and a `QQuickView`
and shows `<exe dir>\qml\main.qml` at 768x1024 using the unit's own Qt DLLs.
`samples/hello-qml` packages it as a full app (`make -C samples/hello-qml`
gives `49000001AA.vbf`).

It does **not** do the widget-state handshake yet, and it has not run on a unit
or in the emulator (QtArbiter doesn't start in the emulator). Treat it as a
starting point. Porting sensus-sdk's `HmiShellBridge` to it is the next step.

## Qt on the unit

* Qt **5.1.0**, MSVC 2008 ABI, `wchar_t` = `unsigned short`, `qreal` = `float`.
* DLLs in `\SD2\APL`; plugins `/SD2/APL/Qt/plugins`, QML imports
  `/SD2/APL/Qt/qml` (QtQuick 2.0, QtQuick.Window 2.0 ...).
* Write QML against **QtQuick 2.0** only. No QtQuick.Controls.

## Destroy the window before you exit

The IHU has a limited number of slots for app windows. On a bench unit (IHU 3.2),
an app that returned from `exec()` without destroying its `QQuickView` seemed to
keep its slot until the unit restarted. When no slot is left, the next app still
opens and looks normal, but closing it can restart the whole unit.

So destroy the view after `exec()`, before the program ends:

```cpp
int rc = QGuiApplication::exec();
view->QQuickView::~QQuickView();   // for a view made with placement new, as in qmlhost
return rc;
```

* **Restart the unit after installing a fixed version.** Lost slots only come
  back with a restart.
* This keeps your app from using slots up. It does not help once they are gone:
  destroying a window that did not get a slot is what seems to restart the unit.
  The unit's own log then has the line
  `Failed to install the display device interrupt handler` from when the app opened.
* An app that crashes or is killed never gets this far, so it probably still
  loses its slot.

## Installing

See [deployment.md](deployment.md): flash the VBF as a new part with your VBF
flashing tool. Status: the package format and the VBF checksums are verified
against a factory app VBF; **installing an OpenIHU app VBF on a car has not been
confirmed yet.**
