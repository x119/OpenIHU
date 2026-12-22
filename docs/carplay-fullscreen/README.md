# Full-screen native CarPlay on the old Volvo SPA IHU (DIY)

By X119 / the OpenIHU community.

Stock CarPlay on the early SPA infotainment unit (the Mitsubishi-built "v3.0" IHU with the 9" portrait
screen, Renesas R-Car, Windows Embedded Compact 7) is a 748×480 letterbox in the lower half of the screen.
This guide and its scripts let you modify **your own** copies of the unit's software so that CarPlay fills
the whole area between the status bar and the climate bar, at its native **748×840**, with correct
proportions and touch that lines up.

**No Volvo software is distributed here.** There are no binaries, no extracts and no prebuilt VBFs. The
scripts read the stock files you already have, find each place to edit by a short byte pattern, and write
new files for you to flash.

> **Android Auto will be affected.** These CarPlay edits resize the home-screen tile that Android Auto
> shares, so after patching, Android Auto's full-screen view will sit in a taller tile than stock and may
> not look right. The Android Auto picture itself isn't changed. A separate guide for full-screen Android
> Auto is coming.

> ⚠️ **At your own risk.** These are unofficial modifications to vehicle software. Keep your stock
> `EXE_32141790.vbf` and `EXE_32141792.vbf` so you can always flash back, and keep the car on a battery
> charger or maintainer while flashing. Never use the screen while driving.

## What you need

- A car with the **old v3.0 IHU**. Newer IHU hardware is different, so don't use this on it.
- Your stock reload files for two parts:
  - `EXE_32141790.vbf`, the **app** part (~243 MB): the CarPlay client.
  - `EXE_32141792.vbf`, the **OS** part (~74 MB): video decoder, renderer and HMI.
- A tool that can flash VBF parts to the IHU (for example a DoIP/UDS diagnostic tool).
- Python 3.8 or newer, with no extra packages, and ~3 GB of free RAM.

## Steps

1. Patch both parts. The app takes about 5 minutes and the OS about 10.

   ```
   python patch_app.py EXE_32141790.vbf EXE_32141790_carplay748x840.vbf
   python patch_os.py  EXE_32141792.vbf EXE_32141792_carplay748x840.vbf
   ```

   Each script checks your input (part number, checksums), prints every change it makes, and verifies the
   result before writing it. If any pattern isn't found exactly once, or the bytes there aren't the stock
   bytes, **it stops and writes nothing**. That means you have a different software build. Don't force it.

2. Flash the **app** file first, then the **OS** file. They are a matched pair: the size the app asks the
   iPhone for must exactly match what the OS decoder expects. With only one of them flashed, CarPlay shows a
   black screen.

3. Check:
   - CarPlay fills the screen from the status bar to the climate bar, and the CarPlay dock is visible.
   - The map's location dot is round, not oval.
   - Taps land where you press, including the dock and the bottom row.
   - There's no grey box in the top-left corner of the full-screen view.
   - The home-screen CarPlay tile still shows its logo.

4. To go back, flash your stock app and OS files as a pair.

## How it works

CarPlay video passes through several stages, and each one had 748×480 built in:

| Stage | Where | Change |
|---|---|---|
| Size the iPhone is asked to render | app: `DiPO.exe` | 748×840, physical height 150 mm for square pixels, 30 fps, touch area and mapping |
| Frame buffer between app and OS | app: `DipoClient.dll`, OS: `DipoSourceFilter.dll` | 460,800 bytes → 2 MiB (a bigger frame is silently dropped, so the screen goes black) |
| Decoder media type | OS: `DipoSourceFilter.dll` | 748×840, exactly matching the app |
| Decoder start-up width | OS: `DecoderFilterH264.dll` | a 748-wide stream is announced to the decoder as **960 wide** |
| Renderer size check | OS: `DTDVideoRenderer.dll` | 1,843,200 → 3 MiB |
| Window and layouts | OS: `HMIManager.exe`, `layoutCreators.dat` | video at (10,72) 748×840, the 4th home tile can grow to full screen, the normal home screen is unchanged |
| Header plate, logo and title | OS: `HMIManager.exe` | hidden only in CarPlay full screen, and shown again when you leave it |

Every edit is the same length as the bytes it replaces, so nothing moves inside the ROM and no relinking is
needed. Only the compression and checksums are rebuilt around the edits.

**[PATCHES.md](PATCHES.md)** lists every edit with its stock and new bytes and the reason for
it. It also documents the file formats: the VBF container, Volvo's LZSS, the OS's LZ4 slots and the CE ROM.

## Lessons learned (to save you time)

- **The app and OS sizes must match exactly.** Most of the black screens during development came from a mismatch.
- **The decoder start-up width was the missing piece.** Even with every other stage right, 748×840 stayed
  black until the decoder was started at 960 wide. Before that, 576×648 was the largest size that worked.
- **It isn't an H.264 level limit.** The decoder accepts up to 1920×1080.
- **Don't delete shared parts of the interface.** The grey plate over the video belongs to a toolbar part
  that 18 screens use. Hide only CarPlay's own copy, and only in full screen.
- **Heights must be multiples of 4.**

## Status

- These are the CarPlay edits from the build that was tested in a car (B13 app + B17 OS). The scripts were
  checked byte for byte against those builds.
- The CarPlay-only combination, with stock Android Auto, hasn't been driven in a car yet. Please report what you see.
- Tested on one software level. The scripts stop safely on any other.

## Credits

Reverse engineering and car testing by X119 and the OpenIHU community. The "start the decoder at 960 wide"
trick is **sls13n**'s finding. None of sls13n's code is used here. Thanks also to tomsek for the
tips on the old decoder.

## Disclaimer

Not affiliated with Volvo Cars, Mitsubishi Electric, Apple or Google. All trademarks belong to their owners.
This is a non-commercial community project and is not affiliated with any paid product. Provided "as is",
with no warranty of any kind. Flashing modified software may void your warranty or leave the head unit
unusable until it's re-flashed. You accept all risk.
