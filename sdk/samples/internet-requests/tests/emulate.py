#!/usr/bin/env python3
"""Runs build/pkg/InternetSample.exe, the very file for the unit, in an ARM emulator on a made-up unit.

  python tests/emulate.py                    every story, at the same time
  python tests/emulate.py <story> <A9|A15>   one of them, with the program's log

  needs: pip install "unicorn>=2"

Windows CE, Qt, the HMI, the network framework and the firewall are stand-ins written here. The firewall lets a connection through only while
the host is registered AND a hard permit for the port exists, as the unit in the car does. The stories "http" and "https" send the
eight requests of the guide to the real server, "https" with the program's own BearSSL. One request to any other address:
python tests/emulate.py try A9 https://host/path. It does NOT show that a unit accepts the package, nor that its firewall treats port 80 like port 443."""
import os
import socket
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guide import GUIDE
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORIES = [("ok", "A9"), ("ok", "A15"), ("long", "A9"), ("http", "A9"), ("http", "A15"), ("https", "A9"), ("https", "A15"), ("clock", "A9"), ("noroots", "A9"), ("cut", "A9"), ("answered", "A9"), ("second", "A9"), ("soft", "A9"), ("noframework", "A9"), ("noname", "A9"), ("silent", "A9"), ("slow", "A9"), ("noqml", "A9")]
if len(sys.argv) < 2:
    ps = [(c, subprocess.Popen([sys.executable, os.path.abspath(__file__), *c], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))) for c in STORIES]
    ps.append((("screen",), subprocess.Popen([sys.executable, os.path.join(HERE, "tests", "screen.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")))
    bad = 0
    for c, p in ps:
        text = p.communicate(timeout=100)[0]
        print("%-6s %s%s" % ("FAILED" if p.returncode else "ok", " ".join(c), "\n" + text if p.returncode else "")); bad += p.returncode != 0
    sys.exit("FAILED: %d of %d" % (bad, len(ps)) if bad else 0)
STORY, CPU = sys.argv[1:3]
LIVE = STORY in ("http", "https", "clock", "noroots", "cut", "try")
NOQML = STORY == "noqml"
APP = "\\HDD3\\Qt\\0x000000de\\app\\"
URL = sys.argv[3] if STORY == "try" else "http%s://jsonplaceholder.typicode.com" % ("s" if LIVE and STORY != "http" else "")
WAY, HOST = URL.split("/")[0], URL.split("/")[2]
PORT = 443 if WAY == "https:" else 80
ANSWER = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\n  "id": 1,\n  "title": "caf\xc3\xa9"\n}'
ROOTS = open(os.path.join(HERE, "build", "pkg", "cacert.pem"), "rb").read()
STUBS, HEAP, HEAP_SIZE, STACKS, BACK = 0x70000000, 0x20000000, 0x01000000, 0x60000000, 0x700FFF00
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]

uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9 if CPU == "A9" else UC_CPU_ARM_CORTEX_A15)
uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | (0xF << 20))      # the floating-point unit has to be switched on by hand
uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
u32 = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]
i32 = lambda a: struct.unpack("<i", uc.mem_read(a, 4))[0]
w32 = lambda a, *v: uc.mem_write(a, struct.pack("<%dI" % len(v), *[x & 0xFFFFFFFF for x in v]))
uc.mem_map(HEAP, HEAP_SIZE); uc.mem_map(STUBS, 0x100000); uc.mem_map(STACKS, 0x400000)
heap_at = HEAP


def cstr(a):
    b = b""
    while b"\0" not in b: b += bytes(uc.mem_read(a + len(b), 16))
    return b[:b.index(b"\0")].decode("latin-1")


def wstr(a, n=None):
    out = ""
    while n is None or len(out) < n:
        c = struct.unpack("<H", uc.mem_read(a + 2 * len(out), 2))[0]
        if n is None and not c: break
        out += chr(c)
    return out


def alloc(n):
    global heap_at
    a, heap_at = heap_at, heap_at + max(8, (n + 7) & ~7)
    return a


def text(s):
    a = alloc(2 * len(s) + 2); uc.mem_write(a, s.encode("utf-16le") + b"\0\0"); return a


# ---- the program, put into memory as the loader does it ----
exe = open(os.path.join(HERE, "build", "pkg", "InternetSample.exe"), "rb").read()
pe = struct.unpack_from("<I", exe, 0x3C)[0]
opt = pe + 24
entry, base = struct.unpack_from("<I", exe, opt + 16)[0], struct.unpack_from("<I", exe, opt + 28)[0]
uc.mem_map(base, (struct.unpack_from("<I", exe, opt + 56)[0] + 0xFFF) & ~0xFFF)
for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
    vs, va, rs, ro = struct.unpack_from("<4I", exe, opt + struct.unpack_from("<H", exe, pe + 20)[0] + 40 * i + 8)
    uc.mem_write(base + va, exe[ro:ro + min(rs, vs)])
names, by_name, dlls = [], {}, []


def stub(name):
    if name not in by_name:
        by_name[name] = STUBS + 4 * len(names)
        uc.mem_write(by_name[name], b"\x70\x47\x00\xbf")      # bx lr
        names.append(name)
    return by_name[name] | 1


o = base + struct.unpack_from("<I", exe, opt + 104)[0]
while u32(o + 12):
    dlls.append(cstr(base + u32(o + 12)))
    ilt, iat, k = base + (u32(o) or u32(o + 16)), base + u32(o + 16), 0
    while u32(ilt + 4 * k):
        n = cstr(base + u32(ilt + 4 * k) + 2)
        w32(iat + 4 * k, alloc(32) if n.startswith("?staticMetaObject") else stub(n)); k += 1
    o += 20

now, log, props, links, timers, told, written, unknown, sources, fails, order = 1000, [], {}, {}, {}, [], [], set(), [], [], []
layout, stopped, tile = (8, 320, 748, 576, 8, 499, 3), None, None
threads, allocated, texts, registered, wanted, permits, error, made = [], {}, {}, None, None, [], 0, 0
sockets, tried, sent, streams, received = {}, [], b"", [], 0


def arg(i):
    return uc.reg_read(R[i]) if i < 4 else u32(uc.reg_read(UC_ARM_REG_SP) + 4 * (i - 4))


def on_call(_uc, at, _size, _):
    global stopped, tile, registered, wanted, error, made, sent, received
    n = names[(at - STUBS) // 4]
    r = 0
    if n == "LocalAlloc": r = alloc(arg(1)); uc.mem_write(r, bytes(arg(1))); allocated[r] = arg(1)
    elif n == "LocalFree": del allocated[arg(0)]              # twice, or something else: an error here
    elif n == "GetTickCount": r = now
    elif n == "GetLastError": r = 126
    elif n == "GetSystemTime": t = time.gmtime(1e9 if STORY == "clock" else None); uc.mem_write(arg(0), struct.pack("<8H", t[0], t[1], 0, t[2], t[3], t[4], t[5], 0))
    elif n == "CeGenRandom": uc.mem_write(arg(1), os.urandom(arg(0))); r = 1
    elif n == "GetFileSize": assert arg(0) == 101; r = len(ROOTS)
    elif n == "ReadFile": assert arg(0) == 101 and arg(2) == len(ROOTS); uc.mem_write(arg(1), ROOTS); w32(arg(3), len(ROOTS)); r = 1
    elif n == "OutputDebugStringW": log.append(wstr(arg(0)).rstrip())
    elif n == "GetModuleFileNameW":
        t = APP + "InternetSample.exe"; uc.mem_write(arg(1), t.encode("utf-16le") + b"\0\0"); r = len(t)
    elif n == "CreateFileW":
        if arg(1) & 0x40000000: written.append(wstr(arg(0)))
        r = 100
        if wstr(arg(0)).endswith(".pem"): assert wstr(arg(0)).lower() == APP.lower() + "cacert.pem"; r = -1 if STORY == "noroots" else 101
    elif n in ("CreateDirectoryW", "DeleteFileW"): written.append(wstr(arg(0))); r = 1
    elif n in ("WriteFile", "SetFilePointer", "FlushFileBuffers", "CloseHandle", "GetFileAttributesW"): r = 1
    elif n == "CreateThread": threads.append((arg(2), arg(3))); r = 104
    elif n == "LoadLibraryW": order.append(n + " " + wstr(arg(0))); r = 0 if STORY == "noframework" and "Victoria" in wstr(arg(0)) else 104
    elif n == "WideCharToMultiByte":
        assert (arg(0), arg(1), arg(3), arg(6), arg(7)) == (65001, 0, 0xFFFFFFFF, 0, 0)
        b = wstr(arg(2)).encode("utf-8") + b"\0"; r = len(b)
        if arg(5):
            if len(b) > arg(5): r = 0
            else: uc.mem_write(arg(4), b)
    elif n == "MultiByteToWideChar":
        assert (arg(0), arg(1), arg(3)) == (65001, 0, 0xFFFFFFFF)
        t = bytes(uc.mem_read(arg(2), arg(5))).split(b"\0")[0].decode("utf-8") + "\0"; uc.mem_write(arg(4), t.encode("utf-16le")); r = len(t)
    # the network framework; a C++ bool leaves rubbish in the upper bytes
    elif n.startswith("?GetInstance@QVICIFStreamCore"): r = 0x7000E000
    elif n.startswith("?SetOnEventCallback"): assert arg(0) == 0x7000E000 and arg(2) == 100; streams.append(arg(1)); r = 0xABCD0001
    elif n.startswith("?RequestStreamConnection"):
        a, k = u32(arg(1)), u32(arg(1) + 4); assert (arg(0), arg(2), arg(3), u32(arg(4) + 4)) == (0x7000E000, 1, 0, 0) and len(cstr(a)) == k
        wanted = cstr(a); r = 1
    elif n.startswith("?RequestStreamControl"): registered = wanted if arg(1) == 0 else None; order.append("control %d" % arg(1)); r = 1
    elif n.startswith("?SetOffEventCallback"): order.append("off"); r = 0xABCD0001
    # the firewall
    elif n == "FwpmEngineOpen0": assert arg(1) == 10 and u32(arg(3) + 24) == 1; w32(arg(4), 0xF1)
    elif n == "FwpmSubLayerAdd0": assert arg(0) == 0xF1 and u32(arg(1) + 40) & 0xFFFF == 0xFFFF
    elif n == "FwpmFilterAdd0":
        f = arg(1); c = u32(f + 84); assert arg(0) == 0xF1 and u32(f + 80) == 2 and u32(f + 88) == 0x1002 and u32(f + 72) == 4 and u32(u32(f + 76)) == 0xFFFFFFFF
        permits.append((u32(c + 24), u32(c + 28 + 24), u32(f + 24) if STORY != "soft" else 0))
    # Winsock
    elif n == "WSAGetLastError": r = error
    elif n == "WSASetLastError": error = arg(0)
    elif n == "gethostbyname":
        name = cstr(arg(0)); assert name == HOST
        ips = [] if STORY == "noname" else socket.gethostbyname_ex(name)[2] if LIVE else ["10.0.0.1", "10.0.0.2"]
        if not ips: error = 11001
        else:
            l = alloc(4 * len(ips) + 4); a = alloc(4 * len(ips)); uc.mem_write(a, b"".join(socket.inet_aton(i) for i in ips)); w32(l, *[a + 4 * i for i in range(len(ips))], 0); r = alloc(16); w32(r, 0, 0, 2 | 4 << 16, l)
    elif n == "socket": assert (arg(0), arg(1), arg(2)) == (2, 1, 6); r = 200 + len(sockets); sockets[r] = b""
    elif n == "connect":
        fam, port, ip = struct.unpack(">2sH4s", uc.mem_read(arg(1), 8)); tried.append(socket.inet_ntoa(ip)); assert fam == b"\2\0" and arg(2) == 16
        assert port == PORT; hard = (6, port, 8) in permits and registered == "%s//%s:%d/" % (WAY, HOST, port)
        error = 0 if hard else 10013
        if hard and STORY == "second" and len(tried) == 1: error = 10060
        if not error and LIVE: sockets[arg(0)] = socket.create_connection((tried[-1], port), 10)
        elif not error: sockets[arg(0)] = ANSWER
        r = -1 if error else 0
    elif n == "send":
        b = bytes(uc.mem_read(arg(1), arg(2))); sent += b; r = len(b)
        if LIVE: sockets[arg(0)].sendall(b)
    elif n == "select": assert u32(arg(1)) == 1 and u32(arg(1) + 4) in sockets; r = 0 if STORY == "silent" else 1
    elif n == "recv":
        x = sockets[arg(0)]
        if STORY == "cut" and received > 6000: b = b""       # somebody on the way ends the connection
        elif LIVE: b = x.recv(min(arg(2), 700)); received += len(b)
        else: b = x[:7]; sockets[arg(0)] = x[7:]
        uc.mem_write(arg(1), b); r = len(b)
    elif n == "closesocket": x = sockets.pop(arg(0)); r = x.close() or 0 if isinstance(x, socket.socket) else 0
    elif n == "WSAStartup": assert arg(0) == 0x202
    elif n == "GetProcAddressW": r = stub(wstr(arg(1)))
    elif n == "wsprintfW":
        f, k, out, i = wstr(arg(1)), 2, "", 0
        while i < len(f):
            if f[i] == "%": out += wstr(arg(k)) if f[i + 1] == "s" else str(arg(k)); k += 1; i += 2
            else: out += f[i]; i += 1
        uc.mem_write(arg(0), out.encode("utf-16le") + b"\0\0"); r = len(out)
    # Qt
    elif n.startswith("??0QGuiApplication"): order.append("app " + " ".join(cstr(u32(arg(2) + 4 * i)) for i in range(1, u32(arg(1))))); r = arg(0)
    elif n.startswith("?fromWCharArray"): w32(arg(0), text(wstr(arg(1), arg(2)))); r = arg(0)
    elif n.startswith("?utf16@"): r = u32(arg(0))
    elif n.startswith("?fromLocalFile"): w32(arg(0), u32(arg(1))); r = arg(0)
    elif n.startswith("?setSource"): sources.append(wstr(u32(arg(1)))); order.append("source")
    elif n == "??0QVariant@@QAA@H@Z": w32(arg(0), arg(1)); r = arg(0)
    elif n == "??0QVariant@@QAA@ABVQString@@@Z": w32(arg(0), u32(arg(1))); r = arg(0)
    elif n.startswith("?setProperty"): k = cstr(arg(1)); props[k] = wstr(u32(arg(2))) if k in ("status", "response") else u32(arg(2)); r = 1
    elif n.startswith("?timerId"): r = u32(arg(0))
    elif n.startswith("?rootObject"): r = 0 if NOQML and sources[-1].endswith("main.qml") else 0x7000F000
    elif n.startswith("?connect@"): links[cstr(arg(2))[1:]] = (arg(3), cstr(arg(4))[1:]); w32(arg(0), 1); r = arg(0)
    elif n.startswith("?startTimer"): made += 1; timers[made] = [arg(1), now + arg(1), arg(0)]; r = made
    elif n.startswith("?killTimer"): timers.pop(arg(1), None)
    elif n.startswith(("?show@", "?hide@")): told.append(n[1:5])
    elif n.startswith("?exec@"): stopped = "exec"; uc.emu_stop()
    # the HMI
    elif n.startswith("??0QIVI"): order.append("hmi"); r = arg(0)
    elif n.startswith("?getWidgetAttribute"): w32(arg(1), *layout); r = arg(1)
    elif n.startswith("?registerAppDescriptions"): tile = wstr(u32(arg(1))), wstr(u32(arg(3)))
    elif n.startswith("?requestGetStartUp"): w32(arg(1), 0, 0, 0, 0); r = arg(1)
    elif n.startswith(("?report", "?request")) and "QIVI" in n: told.append("%s %d" % (n[1:n.index("@")], arg(1)))
    elif n.startswith("??0"): r = arg(0)
    elif not n.startswith("?"): unknown.add(n)
    uc.reg_write(R[0], r & 0xFFFFFFFF)


uc.hook_add(UC_HOOK_CODE, on_call, begin=STUBS, end=STUBS + 0xEFFF)
SP, EVENT = STACKS + 0x3FFF00, alloc(16)


def call(fn, *args):
    for r, v in zip(R, args): uc.reg_write(r, v & 0xFFFFFFFF)
    uc.reg_write(UC_ARM_REG_SP, SP); uc.reg_write(UC_ARM_REG_LR, BACK | 1)
    try: uc.emu_start(fn, BACK)
    except UcError as e:
        print("\n".join(log)); sys.exit("CRASH on the %s: %s at %x" % (CPU, e, uc.reg_read(UC_ARM_REG_PC)))
    return uc.reg_read(R[0])


def emit(signal, *values):
    """as Qt does it: the slot is found by its name and types in the program's hand-written meta-object"""
    receiver, slot = links[signal]
    meta = call(u32(u32(receiver)), receiver)
    strings, data = u32(meta + 4), u32(meta + 8)
    say = lambda i: bytes(uc.mem_read(strings + 16 * i + i32(strings + 16 * i + 12), i32(strings + 16 * i + 4))).decode()
    got = []
    for i in range(u32(data + 16)):
        name, argc, at = (u32(data + 4 * (u32(data + 20) + 5 * i + k)) for k in range(3))
        assert u32(data + 4 * at) == 43 and all(say(u32(data + 4 * (at + 1 + argc + k))) == "" for k in range(argc))
        got.append("%s(%s)" % (say(name), ",".join({10: "QString"}[u32(data + 4 * (at + 1 + k))] for k in range(argc))))
    a = alloc(4 + 4 * len(values)); w32(a, 0)
    for k, v in enumerate(values): q = alloc(4); w32(q, text(v)); w32(a + 4 + 4 * k, q)
    call(u32(meta + 12), receiver, 0, got.index(slot), a)


SEND = "sendAsked(QString,QString,QString)"


def expected(method, url, body):
    path = url[len(URL):]
    b = body.encode("utf-8")
    return ("%s %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: InternetSample\r\nConnection: close\r\n" % (method, path, HOST)
            + ("Content-Type: application/json; charset=UTF-8\r\nContent-Length: %d\r\n" % len(b) if b else "") + "\r\n").encode() + b


def advance(ms):
    global now
    end = now + ms
    while now < end:
        now += 50
        for i, t in list(timers.items()):
            if i in timers and t[1] <= now: t[1] = now + t[0]; w32(EVENT, i); call(u32(u32(t[2]) + 4 * 6), t[2], EVENT)      # timerEvent is number 6 in QObject's vtable


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok: fails.append(what)


LINE = '0x00000004 0x000000de "" "" 0:3:1:0:0x0a:2'
call(base + entry, 0x1000, 0, text(LINE), 5)
check("it starts and reaches the event loop", stopped == "exec")
check("the application object gets the unit's own command line", "app 0x00000004 0x000000de   0:3:1:0:0x0a:2" in order)
check("application object, then the HMI, then the QML", [x for x in order if x.split()[0] in ("app", "hmi", "source")][:3] == [order[[x[:3] for x in order].index("app")], "hmi", "source"])
check("IVIExtension.dll is loaded late, not imported: %s" % dlls, "LoadLibraryW IVIExtension.dll" in order and not [d for d in dlls if "IVI" in d or "Victoria" in d])
check("Rescue.qml %s" % ("comes when main.qml cannot be loaded" if NOQML else "stays away"), sources[-1].endswith("Rescue.qml" if NOQML else "\\main.qml"))
emit("frameSwapped()")
advance(1000)
check("home screen: place, and the free part below the unit's banner", [props.get(k) for k in ("safeX", "safeY", "safeWidth", "safeHeight", "freeY", "layoutState")] == [8, 320, 748, 576, 499, 3])
check("it stays in its short place: full screen is never asked for", not [n for n in names if "FullScreen" in n])
check("window shown, tile text cleared", told.count("show") == 1 and "hide" not in told and tile == ("", ""))
if STORY == "long":
    before = len(allocated)
    for bad in ("ftp://a/", "https://", "http://a:8080/", "http://a b/", "https://user@a/", "https://" + "a" * 200):
        emit(SEND, "GET", bad, ""); advance(300)
        check("refused: %s: %s" % (bad[:20], props["status"]), props["busy"] == 0 and props["status"].startswith("Failed: not a "))
    emit(SEND, "POST", URL + "/posts", "x" * 5000); advance(300)
    check("a request that is too long is refused, and nothing is left over", (props["busy"], props["status"]) == (0, "Failed: the request is too long") and len(allocated) == before and len(threads) == 1 and not wanted)
elif STORY == "try":
    emit(SEND, "GET", URL, ""); advance(2300); call(*threads[-1]); advance(300)
    print("\n".join(x for x in log if x[:5] in ("[tls]", "[inte")) + "\n" + props["response"][:300]); sys.exit(0)
elif not NOQML:
    ASK = ("GET", URL + ("/posts" if STORY == "cut" else "/posts/1"), "") if LIVE else ("POST", URL + "/posts", '{"title":"caf\u00e9"}')
    before = len(allocated)
    check("nothing is sent before the button", len(threads) == 1 and not wanted)
    emit(SEND, *ASK); emit(SEND, "GET", URL + "/other", "")
    check("button: 'sending' at once, a second press changes nothing", (props["busy"], props["status"], props["response"]) == (1, "Sending request...", "") and len(streams) == (STORY != "noframework"))
    if STORY == "answered": call(u32(u32(streams[0]) + 8), streams[0], 0, 0, 0); advance(300)
    elif STORY == "noframework": advance(300)
    else: advance(1500); check("it gives the framework two seconds", len(threads) == 1); advance(800)
    check("then the request is on a thread of its own", len(threads) == 2)
    if STORY == "slow":
        advance(31000)
        check("30 seconds without an answer: it says so and can be used again", (props["busy"], props["status"]) == (0, "No answer within 30 seconds"))
        call(*threads[1])
    else:
        call(*threads[1]); advance(300)
    want = {"soft": "Not connected, error 10013 (the unit's firewall)", "noframework": "Not connected, error 10013 (the unit's firewall)", "noname": "Name not found, error 11001", "silent": "No answer, error 10060", "slow": "No answer within 30 seconds",
            "clock": "Certificate not valid today: is the clock right?, error 54", "noroots": "Certificate not trusted, error 62", "cut": "No answer, error 31"}.get(STORY, "HTTP/1.1 200 OK")
    check("on the screen: %r" % props["status"], (props["busy"], props["status"]) == (0, want))
    if want.startswith("HTTP"):
        check("the body: %r" % props["response"], (GUIDE[0][5] if LIVE else '{\n  "id": 1,\n  "title": "caf\u00e9"\n}') in props["response"])
        if WAY == "http:": check("the request itself, its length counted in bytes: %r" % sent, sent == expected(*ASK))
        else: check("the host's name can be read on the way, the request cannot", HOST.encode() in sent and b"/posts" not in sent and b"HTTP/1" not in sent)
    else: check("no body", props["response"] == "")
    if STORY == "second": check("the second address is used when the first does not answer", tried == ["10.0.0.1", "10.0.0.2"])
    check("the host is given back", registered is None and (STORY == "noframework" or [x for x in order if x[:3] != "Loa"][-2:] == ["control 1", "off"]))
    kept, roots = len(allocated) - before, ROOTS.count(b"BEGIN CERT") if WAY == "https:" and STORY != "noroots" else 0
    check("%d of %d roots read" % (sum("%d roots" % roots in x for x in log) and roots, roots), not roots or any("] %d roots" % roots in x for x in log))
    check("sockets closed, memory freed but for the roots, no timer left over", not sockets and 2 * roots <= kept <= 3 * roots and all(t[0] != 200 for t in timers.values()))
    if want.startswith("HTTP"):
        for name, method, path, body, code, part in GUIDE:
            sent = b""
            emit(SEND, method, URL + path, body); advance(2300); call(*threads[-1]); advance(300)
            check("%s: %s, %d letters" % (name, props["status"], len(props["response"])), (WAY == "https:" or sent == expected(method, URL + path, body)) and props["busy"] == 0 and len(allocated) == before + kept
                  and (not LIVE or (props["status"].startswith("HTTP/1.1 %d " % code) and part in props["response"] and props["response"].rstrip()[-1] in "]}")))
        check("all with the same permits", permits == [(6, 443, 8), (6, 80, 8), (17, 53, 8)])
told.clear(); emit("notifyWillSetWidgetState()"); layout = (0, 0, 0, 0, 0, 0, 6); advance(500)
check("during the change it answers 'no capture' and stays visible", told == ["reportWillSetWidgetStateCompleted 1"])
layout = (10, 56, 748, 856, 10, 56, 4); told.clear(); emit("notifyDidSetWidgetState()")
check("full screen: new place, answered 'first draw completed'", told == ["reportDidSetWidgetStateCompleted 0"] and (props["safeY"], props["freeY"], props["safeHeight"]) == (56, 56, 856))
told.clear(); emit("notifyWillSetWidgetState()"); layout = (0, 0, 0, 0, 0, 0, 2); emit("notifyDidSetWidgetState()")
check("collapsed: hidden, name and picture given", "hide" in told and tile == ("Internet Sample", APP + "tile_icon.png"))
advance(7000)
check("its timer ends by itself", not timers)
check("written to: its own data folder only %s" % sorted(set(written)), all(w.lower().startswith("\\hdd3\\qt\\0x000000de\\data") for w in written))
check("no call without a stand-in %s" % (sorted(unknown) or ""), not unknown)
print("\n".join(log))
sys.exit("FAILED: %s" % fails if fails else 0)
