# Internet Sample

A small sample for developers: how an app on a Volvo Sensus head unit makes HTTP and HTTPS requests. One build for the IHU 3.0, 3.1 and 3.2.

![The app: a row of eight buttons, the switch between HTTPS and HTTP, the request that was sent, the status 201 Created and the JSON response](docs/app.png)

Choose HTTPS or HTTP and tap a button. The app sends the request to [JSONPlaceholder](https://jsonplaceholder.typicode.com), a free test server, and shows the response.

> [!CAUTION]
> Tested in an emulator only, not in a car yet. Use it at your own risk.

## How it works

The unit's firewall refuses an ordinary `connect()` with error 10013. Two things together open it:

1. **Register the host** with the unit's framework (`register_host`).
2. **Add a hard permit** for the port to the Windows firewall (`open_firewall`).

After that, ordinary sockets work. All of it is in [`src/internet.c`](src/internet.c). For `https://`, [`src/tls.c`](src/tls.c) adds TLS 1.2 with [BearSSL](https://www.bearssl.org/) and checks the server's certificate against `content/cacert.pem`.

## Use it in your own app

```c
#include "internet.h"

/* both on the main thread */
internet_send(L"GET", L"https://example.com/", L"");      /* method, address, body */

/* then from a timer, until it returns 0 */
if (!internet_poll()) ihu_log(L"%s: %s", internet_status, internet_response);
```

The buttons are the list `requests` in [`qml/main.qml`](qml/main.qml): add a line to get another one.

If you start from this project, change `PackageID`, `PartNumber`, `ApplicationName` and `ViewProcess` in `app.conf`, and the GUID `OUR_SUBLAYER` in `src/internet.c`.

## Build

Needs Python 3.9 or later. Run it from this folder, `sdk/samples/internet-requests`. It is not part of the SDK's `make`, as it brings its own compiler.

```
pip install ziglang "unicorn>=2" PySide6-Essentials pillow

python build.py package       the app's folder, in build/pkg
python build.py car <XX>      a VBF for a USB stick; <XX> is two capital letters, new ones each time
python tests/emulate.py       the tests (after "package")
python tools/preview.py       the app's screen on a PC
```

## Licence

[MIT](LICENSE), like the rest of the SDK. With thanks to:

- [BearSSL](https://www.bearssl.org/) by Thomas Pornin (MIT)
- Mozilla's certificate list, from [certifi](https://github.com/certifi/python-certifi) (MPL 2.0)
- [JSONPlaceholder](https://github.com/typicode/jsonplaceholder) by typicode

An independent community project, not affiliated with or endorsed by Volvo. All trademarks belong to their owners.
