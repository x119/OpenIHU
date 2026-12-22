# Full-screen native CarPlay on the old (v3.0) Volvo SPA IHU: the patches

This folder tells you **how** to make Apple CarPlay fill the centre screen at its native 748×840, and gives you
scripts that make those edits to **your own** stock software files. It contains no Volvo software, no extracts
and no prebuilt files. The scripts only hold short byte patterns used to find each place to edit.

> ⚠️ You flash the result at your own risk. Keep your stock `EXE_32141790.vbf` and `EXE_32141792.vbf` so you can
> always go back. Use a stable power supply on the car while flashing.

## What you get

| File | What it does |
|---|---|
| `patch_app.py` | stock `EXE_32141790.vbf` (app part) → patched VBF. Edits `DiPO.exe` and `DipoClient.dll`. ~5 min |
| `patch_os.py` | stock `EXE_32141792.vbf` (OS part) → patched VBF. Edits the CarPlay video chain and HMI. ~10 min |
| `vbf_tool.py` | unpack a VBF to its decoded blocks (and the OS's CE ROM image), and repack edited blocks |
| `ihulib.py` | the container code (VBF, Volvo LZSS, LZ4 frames, CE ROM, FAT32) all scripts use |

Pure Python 3.8+, no packages to install.

```
python patch_app.py EXE_32141790.vbf EXE_32141790_carplay748x840.vbf
python patch_os.py  EXE_32141792.vbf EXE_32141792_carplay748x840.vbf
```

Flash **both**. App and OS must agree on the video size, or CarPlay goes black.

Each script:
- checks the part number, the VBF `file_checksum` and every block CRC16 of your input;
- finds every edit by its byte pattern, inside the one file or ROM module it belongs to;
- **stops** if a pattern is found zero times or more than once, or if the bytes there are not the stock bytes
  (a different firmware build: don't force it);
- prints every change it makes;
- re-encodes, decodes the result again and compares it with the patched data before writing anything.

## Status and credits

- These are the CarPlay edits of the build that was tested in a car: **B13 app + B17 OS** (native 748×840,
  correct aspect, touch aligned, grey header plate gone). The B17 OS also holds Android Auto work; those
  edits are **left out** here (see "Left out" below).
- The OS scripts were checked byte for byte against B17 (and the decoder edit against B15, also car-tested).
  The app script against B13. See "Verification".
- **This CarPlay-only combination (stock Android Auto) has not itself been driven in a car yet.** Stock
  Android Auto shares the home screen's fourth tile with CarPlay, so with these edits Android Auto's full
  screen view will sit in a taller tile than stock; the Android Auto picture itself is not changed. Report
  what you see.
- The decoder "start at 960 wide" trick (DEC-1/DEC-2) is **sls13n**'s finding: the old IHU's H.264 decoder
  firmware does not like every resolution, and announcing a 748-wide stream as 960 wide makes 748×840 decode.
  Thanks to sls13n. None of that code is used here.

## How the parts are built

### VBF (both parts)

A text header (`vbf_version`, `header { ... file_checksum = 0x...; }`), then blocks:
`address (u32 BE) | length (u32 BE) | data | CRC16 (u16 BE)`.

- `data_format_identifier = 0x10`: each block's data is Volvo LZSS (below).
- Block CRC16 = CRC-16/CCITT (poly 0x1021, init 0xFFFF; Python `binascii.crc_hqx(data, 0xFFFF)`) over the
  **decoded** data.
- `file_checksum` = CRC-32 (zlib) over everything after the header's closing `}`. Only that hex number changes,
  the header text keeps its length.

### Volvo LZSS (data_format 0x10)

MSB-first bit stream:
- `1` + 8 bits: literal byte.
- `0` + 10 bits `p` + 4 bits `n`: copy `n + 2` bytes from ring position `p - 1`. `p = 0` ends the stream.
- Ring: 1024 bytes, zero filled, written at (output position mod 1024).

Since ring positions follow the output position, an edit that keeps lengths only affects the tokens from just
before the edit to 1024 bytes after it. The scripts decode once noting token boundaries, re-encode only those
spans, and keep every other bit of your file as it was (`ihulib.lzss_splice`).

### App part `EXE_32141790`

Block 1 decodes to a ~400 MB **FAT32** volume. `DiPO.exe` and `DipoClient.dll` are under `/APL/`. The scripts
read the FAT to get each file's bytes and where they sit on the volume, so patterns are searched per file.

### OS part `EXE_32141792`

- Block 1 decodes to **4 MiB slots**, each `checksum (u32 LE) | decoded size (u32 LE) | frame size (u32 LE)`
  followed by a raw **LZ4 block**. `checksum` = 32-bit sum of the slot's little-endian words after the
  first one (to the slot end, or to the block end for the last slot).
- The decoded frames joined = the **Windows CE ROM image** (`nk`, loads at 0x8C000000): `ECEC` at +0x40 and
  the ROMHDR address at +0x44. The ROMHDR's module table gives each exe/dll's sections (`o32` data pointers),
  the file table gives files such as `layoutCreators.dat`. All the edited sections are stored uncompressed.
- Blocks 0, 2 and 3 are not touched (block 2 is the decoder/scaler firmware; block 0 records block 1's
  length, so block 1's decoded length must not change, and it doesn't).

Re-packing a changed frame (`ihulib.lz4_splice`): only the LZ4 sequences whose output holds an edited byte,
or whose match copies one, are re-encoded (optimal parse), the trailing literals are merged into the next
sequence, and the slot checksum is recomputed. The slots are nearly full (the last one has 0 bytes spare),
so if a frame would grow past its slot, other windows of that frame are re-encoded with the optimal parser
until the bytes are won back. A frame whose payload changes length shifts the rest of its slot, so the LZSS
step re-encodes from there to that slot's end: that is why `patch_os.py` takes ~10 minutes.

## The edits

Offsets are from the start of the file (app) or of the module's first section / the ROM file (OS), in the
stock build these were made on (SHA-256 of stock `EXE_32141790.vbf` `1B03C75E…779F0518`, of `EXE_32141792.vbf` `473D03B8…7301ACE6`). The scripts
don't rely on offsets: they search the pattern, then check the stock bytes.

All code is ARM (32-bit, little endian). `movw` is used where a value doesn't fit an ARM rotated immediate.

### App part: `DiPO.exe` (CarPlay client)

| id | file offset | stock → new | what and why |
|---|---|---|---|
| DIPO-1 | 0xcc50 | `mov r3,#480 … mov r2,#424 …` → `movw r3,#840 … movw r2,#72 …` | start-up video area (10,424,748,480) → (10,72,748,840) |
| DIPO-2 | 0x11edc | `mov r3,#748` → `movw r3,#748` | screen widthPixels sent to the iPhone (same value) |
| DIPO-3 | 0x11eec | `mov r3,#480` → `movw r3,#840` | screen heightPixels sent to the iPhone: **the phone renders 748×840** |
| DIPO-4 | 0x11f0c | `mov r3,#60` → `mov r3,#30` | maxFPS 60 → 30: keeps the larger stream within the decoder's throughput |
| DIPO-5 | 0x11fcc | `mov r3,#134` → `movw r3,#134` | widthPhysical mm (same value) |
| DIPO-6 | 0x11fdc | `mov r3,#86` → `movw r3,#150` | heightPhysical 86 → 150 mm, so iOS keeps square pixels |
| DIPO-7..10 | 0x21530..0x21560 | x 10, y 462→72, w 748, h 480→840 | screen object (touch area) |
| DIPO-11 | 0x225cc (44 B) | `x - [this+0xf0]`, `y - [this+0xf4]` → `(x-10)*256>>8`, `(y-72)*256>>8` | touch coordinates relative to the panel at (10,72), 1:1 |
| DIPO-12..15 | 0x233d0..0x23400 | `ldr r3,[sp,#…]` → `movw r3,#10/#72/#748/#840` | the HMI's video-area event is ignored: area stays (10,72,748,840) |

### App part: `DipoClient.dll`

| id | file offset | stock → new | what and why |
|---|---|---|---|
| CLI-1 | 0x413d8 | `mov r3,#0x70000 … orr r8,r3,#0x800` → `mov r3,#0x200000 … orr r8,r3,#0` | CarPlay frame buffer 460,800 → 2 MiB: a 748×840 keyframe doesn't fit 450 KB |
| CLI-2 | 0x414c0 | same at the second site (`orr r6`) | same |
| CLI-3 | 0x41774 | literal `0x00070818` → `0x00200018` | buffer + 24-byte header |

### OS part: video chain

| id | module + offset | stock → new | what and why |
|---|---|---|---|
| DSF-1 | DipoSourceFilter.dll +0x234 | `mov r3,#0x104000; orr r4,r3,#0x2f80` → `mov r3,#0x1cc000; orr r4,r3,#0x320` | media type biSizeImage 748·480·3 → 748·840·3 |
| DSF-2 | DipoSourceFilter.dll +0x248 | `mov sl,#480` → `mov sl,#840` | media type biHeight (biWidth is already 748) |
| DSF-3 | DipoSourceFilter.dll +0x388 | as DSF-1 (`orr r3`) | DecideBufferSize cbBuffer |
| DSF-4 | DipoSourceFilter.dll +0x9b8 | `0x70800` → `0x200000` | largest CarPlay sample accepted: 2 MiB ring (matches CLI-1/2) |
| DSF-5 | DipoSourceFilter.dll +0xdac | literal `0x70818` → `0x200018` | sample buffer size |
| DEC-1 | DecoderFilterH264.dll +0x6d54 | `mov r3,#0` → `cmp r7,#748` | decoder init: r7 = stream width. The removed instruction only zeroed a stack slot the memset above already zeroed |
| DEC-2 | DecoderFilterH264.dll +0x6d64 | `str r3,[sp,#0x34]` → `moveq r7,#960` | a 748-wide stream is announced to the decoder firmware as **960 wide** (sls13n). Without it 748×840 stays black |
| REN-1 | DTDVideoRenderer.dll +0xacfc | `mov r3,#0x1c0000; orr lr,r3,#0x2000` → `mov r3,#0x300000; orr lr,r3,#0` | renderer frame size cap 1,843,200 → 3 MiB |

### OS part: HMIManager.exe (where the video goes)

| id | offset | stock → new | what and why |
|---|---|---|---|
| VPU-1 | +0x9a8558 | `movw r1,#414; mov r3,#480` → `movw r1,#72; movw r3,#840` | CarPlay setVPULayout(10, y, 748, h): video window at (10,72) 748×840 |
| VPU-2 | +0x9abb6c | same, second call site | same |
| TILE-1..4 | +0xa3c3a4, +0xa3cf48, +0xa48d68, +0xa4aca0 | `mov r3,#336` → `mov r3,#576` | home, normal states: 4th tile iMoveOther. LAY-1/LAY-10 move the tile's base y 240 → 0, these add the 240 back, so the normal home screen stays stock |
| TILE-5..7 | +0xa522e8, +0xa52d24, +0xa541c8 | `mov r3,#592` → `mov r3,#832` | same compensation in the Navi/Media/Phone maximised states |
| TILE-8 | +0xa535b4 | `mov r3,#512` → `mov r3,#760` | 4th tile (CarPlay) maximised: iResizeOther, tile height 80 + 760 = 840 |
| TILE-9..11 | +0xa53644, +0xa536b8, +0xa5372c | `mov r3,#0` → `movw r3,#900` | 4th tile maximised: iMoveMedia / iMoveNavi / iMovePhone push the other tiles below the screen |
| STR-1 | sec1 +0x7eab8c | UTF-16 `748x480` → `748x840` | runtime plug bounds of ScrCarPlayVideoArea |
| STR-2 | sec1 +0x7eac78 | UTF-16 `748x480` → `748x840` | plug bounds of CarPlayVideoPanel |
| STR-3 | sec1 +0x7ef792 | UTF-16 `768x592` → `768x840` | plug bounds of ScrCarPlay |

The video window for CarPlay needs **no** edit in the shared window code (`SetVPUDisplayInfo`, +0x2338b0):
for a 748×840 request its stock code already gives window 748×840, clip 748×840. (The B13/B14 builds had
forced CarPlay into Android Auto's window there, which stretched it; B15 gave CarPlay its own window back,
which for CarPlay is exactly the stock behaviour.)

### OS part: HMIManager.exe (header plate, logo, title only in full screen)

In full screen the video sits under the CarPlay tool bar's header plate (the grey block), source icon and
title. These edits hide them in the maximised state only and show the plate again in the normal view. Home
tile logos and every other screen stay stock.

| id | offset | stock → new | what |
|---|---|---|---|
| HIDE-1 | +0x9ad0ac (40 B) | a debug-log call → `getParts; setVisible(source icon, false)` | maximised: hide the CarPlay source icon |
| HIDE-2 | +0x9ad114 | `mov r2,#30` → `mov r2,#2000` | maximised: title y moved off screen |
| HIDE-3 | +0x9ad128 | literal load → the header plate's literal | object for HIDE-4 |
| HIDE-4 | +0x9ad138 (20 B) | a call with (568, 44) on the plate → `setVisible(header plate, false)` | maximised: hide the header plate |
| HIDE-5 | +0x9ad184 (40 B) | a debug-log call → `setVisible(header plate, true)` | normal view: plate back |

### OS part: layoutCreators.dat (screen layouts in the ROM)

Sizes are stored as (height, width) u16 pairs, positions as (y, x).

| id | file offset | stock → new | what |
|---|---|---|---|
| LAY-1 | 0x696d4 | 240 → 0 | ScrHomeScreen: 4th tile placement y |
| LAY-2, 3 | 0x69780, 0x69790 | 512 → 760 | 4th tile resize range |
| LAY-4, 5 | 0x697c0, 0x697cc | 592 → 1000 | Navi tile move range |
| LAY-6, 7 | 0x697e0, 0x697ec | 592 → 1000 | Media tile move range |
| LAY-8, 9 | 0x69800, 0x6980c | 592 → 1000 | 4th tile move range |
| LAY-10 | 0x69814 | 240 → 0 | 4th tile move record base y |
| LAY-11, 12 | 0x69820, 0x6982c | 592 → 1000 | Phone tile move range |
| LAY-13 | 0x69a9c | 768×592 → 768×840 | ScrOtherAppWidget app slot |
| LAY-14 | 0x6f68c | 768×592 → 768×840 | ScrCarPlay screen |
| LAY-15 | 0x6f7a8 | (y102,x10) 748×480 → (y0,x10) 748×840 | ScrCarPlay UscDipoPanel |
| LAY-16 | 0x6f7c0 | height 102 → 0 | ScrCarPlay header touch strip |
| LAY-17..20 | 0x6f818, 0x6f838, 0x6f84c, 0x6f86c | 748×480 → 748×840 | CarPlayVideoPanel, ScalablePanel, DipoTouchPanel, videoArea |
| LAY-21, 22 | 0x6f884, 0x6f8a4 | 748×480 → 748×840 | ScrCarPlayVideoArea, PicVideoArea |

The exact search patterns are in the `PATCHES` tables at the top of `patch_app.py` and `patch_os.py`.

## Left out (Android Auto, in the B13 app / B17 OS but not here)

- App: `AndroidAutoAdapter.dll` (portrait 720×1280 stream, margins, window/clip), `AndroidAuto.exe`.
- OS: `AAPSourceFilter.dll` media type; `DecoderFilterH264.dll` height gates 1000 → 1200 and B16's combined
  960 code (it adds a 720×1280 case; DEC-1/2 here are the B14/B15 CarPlay-only form);
  `NEventWatcher.exe` window hooks and player size; HMIManager `SetVPUDisplayInfo` Android Auto window, the
  two cANDROIDAUTO_PANEL_SPEC consumers, the Android Auto icon/plate/name hide, the Android Auto plug
  strings; `layoutCreators.dat` ScrAndroidAuto entries; OS block 2 (decoder/scaler firmware).

## Verification (done on the stock files the guide was written from)

- `patch_os.py` on the stock OS, decoded again: every byte that differs from B17 is in the "Left out" list,
  plus the decoder init block where B17 has the B16 combined form; that block is byte-identical to B15.
- `patch_app.py` on the stock app, decoded again: `DiPO.exe` and `DipoClient.dll` byte-identical to B13;
  the only volume bytes that differ from B13 are in `AndroidAutoAdapter.dll` and `AndroidAuto.exe`.

## Going back

Flash your stock `EXE_32141790.vbf` and `EXE_32141792.vbf`, as a pair.
