# Deployment

Always keep the stock VBFs for your unit so you can reflash. Test while parked.

## 1. Qt tile apps: flash an APP VBF

`tools/ihu-vbf.py pack` produces a VBF like the factory app deliveries:

* header: `sw_part_type = APP;`, `ecu_address = 0x1201;`,
  `data_format_identifier = 0x00;`, no signature,
  `sw_part_number` = your `PartNumber`;
* block at address `0xFFFFFFFF`: the zip's file name (`0x<PackageID>.zip`);
* block at address `0xFFFFFF02`: the zip;
* each block is `[addr u32 BE][length u32 BE][data][CRC16-CCITT, init 0xFFFF, BE]`;
* `file_checksum` = CRC-32 (zlib) of everything after the header's closing `}`.

Flash it with a VBF flashing tool that accepts a **new part number**. After the
flash, QtArbiter installs the package and the tile appears (expected; not yet
confirmed with an OpenIHU package).

Check a VBF before flashing:

```sh
python3 tools/ihu-vbf.py info  myapp.vbf      # header, blocks, CRCs
python3 tools/ihu-vbf.py unpack myapp.vbf out/ # see exactly what's inside
```

To remove an app, use the car's own uninstall for downloaded apps (if offered),
or reflash.

## 2. Native apps: put files in `\SD2\APL`

Native apps live in `\SD2\APL\OpenIHU\` (convention) and are started by
`ihuboot.exe` through the autostart hook ([native-apps.md](native-apps.md)).
`\SD2\APL` is the app partition. There are two ways to change it.

### a. USB load mode (key file)

At a **cold boot**, the unit's `AppLoader.exe` looks for a USB stick with a
file named `APL_LOAD_MODE_ON.dat` in its root. If it's there, it copies the
stick's whole `\APL` folder tree over `\SD2\APL`, then boots normally.

```
USB stick (FAT32)
  APL_LOAD_MODE_ON.dat         (contents don't matter)
  APL\
    TOM.exe                    (your hooked copy, from ihu-autostart-patch.py)
    OpenIHU\
      ihuboot.exe
      autostart.txt
      hello-tile.exe
```

* Only a real **cold boot** runs the copy (the unit fully powered down, e.g.
  overnight, or a UDS `$11` ECU reset). A screen-off/wake does not.
* If your car has one USB port, the stick must be in at that boot.
* The copy only adds/overwrites files. To undo, copy the stock files back the
  same way.

Status: the copy routine is confirmed in the unit's `AppLoader.exe` (code
reading), but a copy on a car has **not been confirmed** yet. A good first test
is an `autostart.txt` that only runs a program writing a log file.

### b. App-partition VBF

The app partition is also delivered as a VBF (on the unit this SDK was made on,
part `32141790`, ~243 MB, slow to flash). Rebuilding it with extra files is
possible with a flasher that accepts modified, unsigned app blocks, but the SDK
has no tool for it yet. Prefer the USB route for native apps.

## Logs on the car

No serial console in the car: call `ihu_log_to_file()` in native apps; Qt apps
can write into their `data` folder (`\HDD3\Qt\0x<PackageID>\data`).
