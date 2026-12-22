# Trying apps in the emulator

OpenIHU's emulator kit boots the IHU's software in QEMU (`qemu-system-arm`,
vexpress-a15 machine). It needs your own unit's firmware files, so it is not
part of this SDK. With it you can run native apps before going near a car.

1. Work on a **copy** of the kit's disk image (`emmc_real.img`).
2. Copy your files in (needs `mtools`):
   ```sh
   cp emmc_real.img emmc_dev.img
   printf 'wait 5\r\n\\SD2\\APL\\OpenIHU\\hello-tile.exe\r\n' > autostart.txt
   emu/ihu-emu-install.sh emmc_dev.img samples/hello-tile/hello-tile.exe autostart.txt -- AMM.exe
   ```
   `-- AMM.exe` puts `ihuboot.exe` in the slot of a boot-table program (AMM, an
   app the emulator doesn't need), so it starts in boot group 3 without the
   autostart hook.
3. Point the kit's `run-ihu.sh` at `emmc_dev.img` and boot. Home screen takes
   5-10 minutes (QEMU emulates the CPU in software).
4. Watch the serial log for your `ihu_log` lines:
   ```
   [ihuboot] OpenIHU launcher started
   [ihuboot] wait 5 s
   [ihuboot] start \SD2\APL\OpenIHU\hello-tile.exe -> 1
   [hello-tile] start
   [hello-tile] window fe070002 screen 1024x600
   [hello-tile] EGL 1.4
   [hello-tile] surface 768x1024
   ```

Debugging: add `-s` to QEMU and attach `gdb-multiarch` (target remote :1234).
Images load at 0x10000. Use conditional hardware breakpoints, since every
process shares those low addresses.

Limits: the emulator gets through the first boot groups only. QtArbiter (and so
Qt tile apps) and WatchDog don't start there, and the GPU is a software
stand-in, so check performance on a real unit.

![hello-tile in the emulator](img/hello-tile-emulator.png)

Emulator quirks (not seen on real hardware so far):

* The emulator's stand-in GL copies every `eglSwapBuffers` straight to the
  whole screen, so the HMI's frames and your app's frames take turns on screen.
  Take screenshots right after your app swaps.
* Its shader interpreter mis-handles `vec4(vec2, float, float)` constructors in
  vertex shaders (one triangle floods the screen). Pass full `vec4` clip-space
  positions as the attribute (as `hello-tile` does) and keep shaders simple.
