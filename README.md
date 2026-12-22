# OpenIHU

**Take control of your Volvo.** An open, non-commercial development community building new apps for Sensus, the infotainment system in SPA and CMA platform cars.

Website: https://openihu.com

## Why OpenIHU exists

Volvo has decommissioned several connected apps on the older SPA1 Sensus platform: Local Search, Weather, Wikilocation, Yelp and Internet Maps. The HERE services they relied on are gone, and Volvo has said there will be no replacement apps.

So we're building our own. OpenIHU's goal is new apps for Sensus that actually work: replacements for what was switched off, apps Sensus never had, and the tools and documentation that let anyone develop for the platform.

## What the community has done so far

- **Full-screen CarPlay and Android Auto** on the portrait centre display, instead of the small stock window
- **Phone navigation on the DIM**, the driver display behind the wheel

## What's in this repository

| Path | What it is | Status |
|------|------------|--------|
| [`sdk/`](sdk/) | The OpenIHU SDK: toolchain, libraries and a sample app for building Sensus apps | v0.1. The sample app runs in our emulator but hasn't been tested on a car yet |
| [`docs/carplay-fullscreen/`](docs/carplay-fullscreen/) | Full-screen native CarPlay (748×840): a guide and patch scripts that you run on your own files | Scripts reproduce the car-tested build byte for byte. CarPlay-only with stock Android Auto not yet tested in a car. Android Auto guide coming soon |

The SDK builds on [sensus-sdk](https://github.com/sls13n/sensus-sdk) by Saki (sls13n). Huge thanks required there.

## Get involved

We're looking for developers, reverse engineers, testers with SPA/CMA cars, and designers. Try the SDK, open an issue when something breaks, and send a pull request when you fix it.

## Important

- **No Volvo files are distributed here.** Anything that needs Volvo software works on files from your own car.
- **Use at your own risk.** Modifying your car's infotainment system can leave it in a state that needs a dealer to recover. Keep your stock files so you can restore them.
- **OpenIHU is non-commercial.** We don't sell anything, and nobody is authorised to sell anything on our behalf. Aurora / IHU Deployment is a separate commercial venture, is not part of OpenIHU, and isn't supported here.
- OpenIHU is a community project and is not affiliated with or endorsed by Volvo Cars.
