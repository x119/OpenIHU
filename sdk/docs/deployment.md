# Deployment

Always keep the stock VBFs for your unit so you can reflash. Test while parked.

## Flashing tools

The SDK makes VBF files; it does not flash them. You need a VBF flashing tool
that can write to the IHU, such as **OrBit** or **DSA**. These are commercial or
proprietary to Volvo, so OpenIHU doesn't supply or support them, and isn't
affiliated with their makers. For the methods below the tool must accept a new
part number (tile apps) or a modified, unsigned app block (native apps).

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

## 2. Native apps: add files to the app partition VBF

Native apps live in `\SD2\APL\OpenIHU\` (convention) and are started by
`ihuboot.exe` through the autostart hook ([native-apps.md](native-apps.md)).
`\SD2\APL` is the app partition, which is delivered as its own VBF (on the
unit this SDK was made on, part `32141790`, ~243 MB, slow to flash).

To install a native app, rebuild that VBF from **your own stock copy** with
the extra files added, and flash it with a flasher that accepts modified,
unsigned app blocks:

1. Unpack your stock app VBF. Its block 1 decodes to a FAT32 volume; the
   `vbf_tool.py` in [docs/carplay-fullscreen](../../docs/carplay-fullscreen)
   unpacks and repacks it.
2. Add `OpenIHU\` (ihuboot.exe, autostart.txt, your app) and your hooked
   program (from `ihu-autostart-patch.py`) to the volume, e.g. with `mtools`.
3. Repack, check it with `vbf_tool.py info`, and flash.

Keep the stock VBF to roll back. Status: this route has **not been tested on a
car yet** for native apps.

## Logs on the car

No serial console in the car: call `ihu_log_to_file()` in native apps; Qt apps
can write into their `data` folder (`\HDD3\Qt\0x<PackageID>\data`).
