# System notes

What OpenIHU has learned about the IHU's software that matters to app writers.
Addresses and names are from one unit's firmware and may differ on yours.

## Boot chain

1. `AppLoader.exe` mounts the eMMC (`\SD`, `\SD2`), then starts `Startup.exe`.
2. `Startup.exe` ("SYMBIO") starts the apps from a built-in table in groups,
   each group waiting on a named event: g1 HMIManager, g2 VehicleFunction,
   g3 TOM/AMM, g4 Navi/BT/RSM, g5 Player/Radio ... g11 QtArbiter ...
   g19 WatchDog. HMIManager, VehicleFunction and Navi are in the OS image; the
   rest are `\SD2\APL\*.exe`.
3. `QtArbiter.exe` (`\SD2\APL`) runs the Qt app packages in `\HDD3\Qt`.

## Talking to the HMI (HMIManager)

Volvo's native apps are "FDB servers" for HMIManager, through
`UICommonLib.dll` (Qt apps: `QtUICommonLib.dll`, `QtIPCCommLib.dll`):

* the app pushes `UI_FUNCDB_SERVER_REGISTRATION` into the shared queue
  `UI_FUNCDB_QUEUE_EVENT`, signals `UI_FUNCDB_CLIENT_EVENTWAIT_NAME`, and waits
  on `UI_FUNCDB_SERVER_FUNCWAIT_<id>`;
* HMIManager connects only to process names in its own built-in client list
  (~35 names, compared upper-case). **A new exe name is not in that list**, so a
  new native app can't register as an HMI screen. That's why native OpenIHU
  apps draw their own topmost window, and why tile apps go through QtArbiter.

## Keys

Steering-wheel and hard keys are routed by a static table to HMIManager and
QtArbiter only. QtArbiter forwards them to the foreground Qt app
(`NTF_notifyKeyEvent(key,type)`), and a Qt app can ask to keep them from the
HMI (`NTF_requestSuppressHardkey`). Native apps see touch, but not wheel keys.

## Display and graphics

* Centre display: portrait; the GL surface is 768 x 1024.
* GPU: PowerVR (SGX on the R-Car H2), OpenGL ES 2.0 via `libEGL.dll` /
  `libGLESv2.dll`. EGL 1.4. RGB565 window surfaces work.
* Projection (CarPlay/Android Auto) has its own pipeline; apps don't draw there.
* The driver display's map area (12.3-inch display, 640 x 480) can show an app's
  picture: see [samples/dim-custom-image](../samples/dim-custom-image/).

## coredll

The SDK's `spec/coredll.spec` lists the functions checked against the unit's
`coredll.dll` exports by name. CE has no `SetEvent`/`ResetEvent` exports; they
are `EventModify(h, 3)` / `EventModify(h, 2)` (in `ce.h`).
