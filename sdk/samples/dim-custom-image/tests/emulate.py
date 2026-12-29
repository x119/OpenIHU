#!/usr/bin/env python3
"""Runs build/pkg/DisplaySample.exe, the very file for the unit, in an ARM emulator on two made-up units: an IHU 3.0 (Cortex-A9,
display driver 11.37) and an IHU 3.2 (Cortex-A15, 11.103).

  python tests/emulate.py            all stories on both, many at the same time
  python tests/emulate.py <story> <3.0|3.2> [-v]

  needs: pip install "unicorn>=2" pillow

Windows CE, Qt, the HMI, the display's driver and GraphicsLib are stand-ins written here. The driver checks every write: only the registers of
plane 2 that the app may change, only addresses that belong to the car or to memory that is reserved at that moment. The numbers of the registers
and what the library does with them were read from the firmware of both units. It does NOT show that a
car's driver answers in the same way, nor what the driver display makes of the picture."""
import io
import os
import struct
import subprocess
import sys
import zlib

from PIL import Image
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORIES = ["start", "pictures", "video", "video-file", "video-end", "stop", "leave", "drives", "died", "restarted", "crash", "hidden", "taken", "other-app", "other-driver", "no-note", "small", "no-memory", "bad-files", "noqml"]
if len(sys.argv) < 2:
    todo = sorted([(s, u) for s in STORIES for u in ("3.0", "3.2")], key=lambda c: not c[0].startswith("video"))      # the long ones first
    many = max(2, min(12, (os.cpu_count() or 4) // 2))
    bad, running = 0, []
    while todo or running:
        while todo and len(running) < many:
            c = todo.pop(0); running.append((c, subprocess.Popen([sys.executable, os.path.abspath(__file__), *c], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")))
        c, p = running.pop(0)
        text = p.communicate(timeout=300)[0]
        print("== %s: %s\n%s" % (" ".join(c), "FAILED" if p.returncode else "ok", text if p.returncode or "-v" in sys.argv else "".join(x + "\n" for x in text.splitlines() if x.startswith("ok"))))
        bad += p.returncode != 0
    sys.exit("FAILED: %d" % bad if bad else print("all stories passed"))
STORY, UNIT = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "3.2"
assert STORY in STORIES and UNIT in ("3.0", "3.2")
APP, DATA = "\\HDD3\\Qt\\0x000000dd\\app\\", "\\HDD3\\Qt\\0x000000dd\\data\\"
STUBS, HEAP, STACKS, BACK, VIDEO, APART = 0x70000000, 0x20000000, 0x60000000, 0x700FFF00, 0x30000000, 0x20000000
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9 if UNIT == "3.0" else UC_CPU_ARM_CORTEX_A15)
uc.reg_write(UC_ARM_REG_C1_C0_2, uc.reg_read(UC_ARM_REG_C1_C0_2) | (0xF << 20)); uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
u32 = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]
i32 = lambda a: struct.unpack("<i", uc.mem_read(a, 4))[0]
w32 = lambda a, *v: uc.mem_write(a, struct.pack("<%dI" % len(v), *[x & 0xFFFFFFFF for x in v]))
uc.mem_map(HEAP, 0x04000000); uc.mem_map(STUBS, 0x100000); uc.mem_map(STACKS, 0x400000); uc.mem_map(VIDEO, 0x02000000)
heap_at = HEAP
QT = 0x40000000; uc.mem_map(QT, 0x200000)             # what Qt gives back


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
    assert heap_at < HEAP + 0x04000000, "the program takes ever more memory"
    return a


def text(s):
    a = alloc(2 * len(s) + 2); uc.mem_write(a, s.encode("utf-16le") + b"\0\0"); return a


names, by_name = [], {}


def stub(name):
    if name not in by_name:
        by_name[name] = STUBS + 4 * len(names); uc.mem_write(by_name[name], b"\x70\x47\x00\xbf"); names.append(name)      # bx lr
    return by_name[name] | 1


exe = open(os.path.join(HERE, "build", "pkg", "DisplaySample.exe"), "rb").read()
pe = struct.unpack_from("<I", exe, 0x3C)[0]
opt = pe + 24
entry, base, room = (struct.unpack_from("<I", exe, opt + o)[0] for o in (16, 28, 56))
uc.mem_map(base, (room + 0xFFF) & ~0xFFF)


# ---- the display ----
class Dtd:
    """the display unit as this unit's DTD.dll has it, and the car's map on plane 2"""
    CARS = [0x50000000, 0x50130000]
    # the driver's numbers of plane 2's registers P2DSXR, P2DSYR, P2DPXR, P2DPYR, P2DSA0R, P2DSA1R, and of the second output's DS2PR
    WIDE, HIGH, X, Y, FIRST, SECOND, ORDER = (0x1B0, 0x1B1, 0x1B2, 0x1B3, 0x1B4, 0x1B5, 0x274) if UNIT == "3.0" else (0x1B2, 0x1B3, 0x1B4, 0x1B5, 0x1B6, 0x1B7, 0x27D)
    regs = {r: 0x1000 + r for r in range(0x170, 0x298)}
    regs.update({WIDE: 640, HIGH: 480, X: 0, Y: 0, FIRST: CARS[0], SECOND: CARS[1], ORDER: 0x20})
    before = dict(regs)
    pieces, writes, shows, version = {}, 0, 0, "11.37" if UNIT == "3.0" else "11.103"
    settings = {"DriverDisplaySkin": 1, "DriverDisplayBackGround": 2, "CombinedInstrument": 1 if STORY == "small" else 2, "ScreenThemesOrSkins": 4}

    def picture():
        a = Dtd.regs[Dtd.FIRST]
        n = Dtd.regs[Dtd.WIDE] * Dtd.regs[Dtd.HIGH] * 4
        return a, bytes(uc.mem_read(a - APART, n))
    def mine(): return [a for a, n in Dtd.pieces.values()]
    def car(): return all(Dtd.regs[r] == Dtd.before[r] for r in Dtd.regs if r != Dtd.ORDER) and not Dtd.pieces

    def write(b):
        n = b[0]; assert len(b) == 1 + 3 * n and n == 2, b
        for i in range(n):
            r, v, mask = b[1 + 3 * i:4 + 3 * i]
            assert mask == 0xFFFFFFFF
            assert r in (Dtd.FIRST, Dtd.SECOND) and (v in Dtd.CARS or v in Dtd.mine()), "register %x = %x" % (r, v)
            Dtd.regs[r] = v
        Dtd.writes += 1
        a = Dtd.regs[Dtd.FIRST]                          # what is shown lies wholly in memory that is there
        have = 640 * 480 * 4 if a in Dtd.CARS else [m for x, m in Dtd.pieces.values() if x == a][0]
        assert Dtd.regs[Dtd.WIDE] * Dtd.regs[Dtd.HIGH] * 4 <= have, "the display reads past the end of its buffer"


class Thread:
    def __init__(self, fn, a): self.fn, self.a, self.ctx, self.until, self.sp, self.dead = fn, a, None, 0, STACKS + 0x40000 * (len(threads) + 1) - 0x100, False


now, threads, current = 1000, [], None
log, props, links, timers, told, written, unknown, sources, order, files, handles, finds, errors = [], {}, {}, {}, [], [], set(), [], [], {}, {}, {}, []
layout, stopped, tile, crash_handler, hu = (8, 320, 748, 576, 8, 499, 3), None, None, 0, 0
sticks = ["UH1"]


def arg(i): return uc.reg_read(R[i]) if i < 4 else u32(uc.reg_read(UC_ARM_REG_SP) + 4 * (i - 4))
def match(pattern): d, p = pattern.rsplit("\\", 1); a, b = p.split("*"); return [f.rsplit("\\", 1)[1] for f in sorted(files) if f.rsplit("\\", 1)[0].lower() == d.lower() and f.rsplit("\\", 1)[1].startswith(a) and f.endswith(b)]
def found(at, name): uc.mem_write(at, struct.pack("<10I", 0x10 if name.startswith("UH") else 0x80, *[0] * 9) + name.encode("utf-16le") + b"\0\0")


def on_call(_uc, at, _size, _):
    try: call_of(names[(at - STUBS) // 4])
    except AssertionError as e: errors.append("%s: %s" % (names[(at - STUBS) // 4], e)); uc.emu_stop()


def call_of(n):
    global stopped, tile, crash_handler, hu
    r = 0
    if n == "LocalAlloc": r = alloc(arg(1))
    elif n == "GetTickCount": r = now
    elif n == "GetLastError": r = 5
    elif n == "OutputDebugStringW": log.append(wstr(arg(0)).rstrip())
    elif n == "GetModuleFileNameW": t = APP + "DisplaySample.exe"; uc.mem_write(arg(1), t.encode("utf-16le") + b"\0\0"); r = len(t)
    elif n == "Sleep":
        assert current, "the program's own thread sleeps"
        current.until = now + max(1, arg(0)); uc.reg_write(R[0], 0); uc.emu_stop(); return
    elif n == "CreateFileW":
        f = wstr(arg(0)); r = 1000 + len(handles)
        if f == "DTD1:": handles[r] = f
        elif arg(1) & 0x40000000:
            if STORY == "no-note" and f.endswith("display.own"): r = 0xFFFFFFFF
            else:
                written.append(f); handles[r] = [f, 0]
                if arg(4) == 2 or f not in files: files[f] = b""
        elif f in files: handles[r] = [f, 0]
        else: r = 0xFFFFFFFF
    elif n == "WriteFile": f = handles[arg(0)][0]; files[f] += bytes(uc.mem_read(arg(1), arg(2))); w32(arg(3), arg(2)); r = 1
    elif n == "ReadFile": h = handles[arg(0)]; d = files[h[0]][h[1]:h[1] + arg(2)]; h[1] += len(d); uc.mem_write(arg(1), d); w32(arg(3), len(d)); r = 1
    elif n == "GetFileSize": r = len(files[handles[arg(0)][0]])
    elif n == "GetFileAttributesW": f = wstr(arg(0)); r = 0x80 if f in files else 0x10 if f in ("\\HDD3",) else 0xFFFFFFFF
    elif n == "MoveFileW": a, b = wstr(arg(0)), wstr(arg(1)); r = a in files; written.append(b); files.update({b: files.pop(a)} if r else {})
    elif n == "DeleteFileW": f = wstr(arg(0)); written.append(f); r = files.pop(f, None) is not None
    elif n == "CreateDirectoryW": written.append(wstr(arg(0))); r = 1
    elif n in ("FindFirstFileW", "FindNextFileW"):
        if n == "FindFirstFileW": p = wstr(arg(0)); l = list(sticks) if p == "\\UH*" else match(p); r = 5000 + len(finds); finds[r] = l; out = r
        else: l = finds[arg(0)]; out = 1
        if l: found(arg(1), l.pop(0)); r = out
        else: r = 0xFFFFFFFF if n == "FindFirstFileW" else 0
    elif n in ("CreateMutexW", "WaitForSingleObject", "ReleaseMutex", "GetSystemTime", "FindClose", "LocalFree"): r = 5 if n[0] == "C" else 0
    elif n in ("SetFilePointer", "FlushFileBuffers", "CloseHandle"): r = 1
    elif n == "CreateThread": threads.append(Thread(arg(2), arg(3))); r = 104
    elif n == "LoadLibraryW": r = 104; order.append(n + " " + wstr(arg(0)))
    elif n == "GetProcAddressW": r = stub(wstr(arg(1)))
    elif n == "AddVectoredExceptionHandler": crash_handler = arg(1)
    elif n == "wsprintfW":
        f, k, out, i = wstr(arg(1)), 2, "", 0
        while i < len(f):
            if f[i] == "%":
                i += 1; pad = 0
                while f[i].isdigit(): pad = pad * 10 + int(f[i]); i += 1
                v = arg(k); k += 1
                out += wstr(v) if f[i] == "s" else ("%x" % v if f[i] == "x" else str(v - (v >> 31 << 32) if f[i] == "d" else v)).rjust(pad, "0")
            else: out += f[i]
            i += 1
        assert len(out) < 1024
        uc.mem_write(arg(0), out.encode("utf-16le") + b"\0\0"); r = len(out)
    elif n == "VirtualQuery": a = arg(0); w32(arg(1), VIDEO, VIDEO, 4, 0x02000000, 0x1000, 4, 0); r = 28; assert VIDEO <= a < VIDEO + 0x02000000
    elif n == "memcpy": uc.mem_write(arg(0), bytes(uc.mem_read(arg(1), arg(2)))); r = arg(0)
    # the display's driver
    elif n == "DeviceIoControl":
        assert handles[arg(0)] == "DTD1:"
        code, a, k = arg(1), arg(2), arg(3)
        if code == 0x12090003: r = bytes(uc.mem_read(a, k)) == (Dtd.version + "\0").encode("utf-16le")
        elif code == 0x8000000C:
            assert k == 4 and arg(5) == 4 and u32(a) in (Dtd.FIRST, Dtd.SECOND, Dtd.ORDER), "register %x" % u32(a)
            assert STORY != "other-driver"
            w32(arg(4), Dtd.regs[u32(a)]); w32(arg(6), 4); r = 1
        elif code == 0x80000008: Dtd.write(struct.unpack("<%dI" % (k // 4), uc.mem_read(a, k))); r = 1
        else: raise AssertionError("code %x" % code)
    # the unit's library for it
    elif n == "?Open@NPrimarySurface@@QAAHHH@Z": assert (arg(1), arg(2)) == (1, 0); w32(arg(0) + 8, 2); w32(arg(0) + 32, *Dtd.CARS); r = 1
    elif n == "?GetWidth@NSurface@@QAAHXZ": r = 640
    elif n == "?GetHeight@NSurface@@QAAHXZ": r = 480
    elif n == "?GetCurrentDisplayingAddress@NSurface@@QAAKXZ": r = Dtd.CARS[1]
    elif n == "?Show@NPrimarySurface@@QAAXH@Z": assert arg(1) == 0xFFFFFFFF; Dtd.shows += 1; Dtd.regs[Dtd.ORDER] = Dtd.regs[Dtd.ORDER] & ~0xF0 | 0x20
    elif n == "NGFX_CreatePixmapSurface" and STORY == "no-memory" and Dtd.pieces: r = 0
    elif n == "NGFX_CreatePixmapSurface":
        size = arg(0) * arg(1) * 4; a = 0x50000000 + 0x400000 * next(i for i in range(1, 8) if not any(x == 0x50000000 + 0x400000 * i for x, _ in Dtd.pieces.values()))
        r = 0x9000 + len(Dtd.pieces) * 16 + (a >> 22 & 0xF) * 256; Dtd.pieces[r] = (a, size)
    elif n == "NGFX_DeletePixmapSurface": a = Dtd.pieces[arg(0)][0]; assert a not in (Dtd.regs[Dtd.FIRST], Dtd.regs[Dtd.SECOND]), "memory is freed that is on show"; del Dtd.pieces[arg(0)]; r = 1
    elif n == "?GetCurrent3DRenderAddress@NSurface@@QAAKXZ": r = Dtd.pieces[arg(0)][0]
    elif n == "?Open@NUGMAccess@@QAAHKKPAK@Z": assert (arg(1), arg(2)) in Dtd.pieces.values(); w32(arg(3), arg(1) - APART); r = 1
    elif n == "NGFX_GetSurfaceInfo": assert (arg(0), arg(1)) == (0, 1); w32(arg(2), 640, 480, 0, Dtd.CARS[1] - APART, Dtd.CARS[0] - APART, 0)
    elif n.startswith(("??0NPrimary", "??1NPrimary", "??0NUGM", "??1NUGM", "?Close@NUGM")): r = 1
    elif "@APS_" in n and n.startswith("?Get"): r = next((v for k, v in Dtd.settings.items() if k in n), 0)
    elif "@APS_" in n: assert n.startswith(("??0", "??1")), "a setting is to be changed"
    elif n == "?GetInstance@QVICIFHUInfo@@SAPAV1@XZ": r = 0x7000F100
    elif n.startswith("?AddEventCallback@QVICIFHUInfo"): hu = arg(1); r = 1
    # Qt
    elif n.startswith("??0QImage@@"):
        f, r = wstr(u32(arg(1))), arg(0); assert f in files, f
        try: im = Image.open(io.BytesIO(files[f])); im.load()
        except Exception: w32(r + 8, 0, 0, 0)
        else: assert im.mode == "RGB", "the unit's Qt makes something else than 32 bits of it"; uc.mem_write(QT, im.convert("RGBA").tobytes("raw", "BGRA")); w32(r + 8, QT, *im.size)
    elif n.startswith("?isNull@QImage"): r = u32(arg(0) + 8) == 0
    elif n.startswith("?constBits@QImage"): r = u32(arg(0) + 8)
    elif n.startswith("?width@QImage"): r = u32(arg(0) + 12)
    elif n.startswith("?bytesPerLine@QImage"): r = u32(arg(0) + 12) * 4
    elif n.startswith("?height@QImage"): r = u32(arg(0) + 16)
    elif n.startswith("?qUncompress"):
        b = bytes(uc.mem_read(arg(1), arg(2)))
        try: d = zlib.decompress(b[4:]); assert len(d) == struct.unpack(">I", b[:4])[0]
        except zlib.error: d = b""
        w32(QT, 1, len(d), len(d) + 1, 16); uc.mem_write(QT + 16, d + b"\0"); w32(arg(0), QT); r = arg(0)
    elif n.startswith("??0QGuiApplication"): order.append("app " + " ".join(cstr(u32(arg(2) + 4 * i)) for i in range(1, u32(arg(1))))); r = arg(0)
    elif n.startswith("?fromWCharArray"): w32(arg(0), text(wstr(arg(1), arg(2)))); r = arg(0)
    elif n.startswith("?fromLocalFile"): w32(arg(0), u32(arg(1))); r = arg(0)
    elif n.startswith("?setSource"): sources.append(wstr(u32(arg(1)))); order.append("source")
    elif n == "??0QVariant@@QAA@H@Z": w32(arg(0), arg(1)); r = arg(0)
    elif n == "??0QVariant@@QAA@ABVQString@@@Z": w32(arg(0), u32(arg(1))); r = arg(0)
    elif n.startswith("?timerId@"): r = u32(arg(0))
    elif n.startswith("?setProperty"): k = cstr(arg(1)); props[k] = wstr(u32(arg(2))) if k == "note" else u32(arg(2)); r = 1
    elif n.startswith("?rootObject"): r = 0 if STORY == "noqml" and sources[-1].endswith("main.qml") else 0x7000F000
    elif n.startswith("?connect@"): links[cstr(arg(2))[1:]] = (arg(3), cstr(arg(4))[1:]); w32(arg(0), 1); r = arg(0)
    elif n.startswith("?startTimer"): i = max(timers, default=0) + 1; timers[i] = [arg(1), now + arg(1), arg(0)]; r = i
    elif n.startswith("?killTimer"): timers.pop(arg(1), None)
    elif n.startswith(("?show@", "?hide@")): told.append(n[1:5])
    elif n.startswith("?exec@"): stopped = "exec"; uc.emu_stop()
    elif n.startswith("??0QIVI"): order.append("hmi"); r = arg(0)
    elif n.startswith("?getWidgetAttribute"): w32(arg(1), *layout); r = arg(1)
    elif n.startswith("?registerAppDescriptions"): tile = wstr(u32(arg(1))), wstr(u32(arg(3)))
    elif n.startswith("?requestGetStartUp"): w32(arg(1), 0, 0, 0, 0); r = arg(1)
    elif n.startswith(("?report", "?request")) and "QIVI" in n: told.append(n[1:n.index("@")])
    elif n.startswith("??0"): r = arg(0)
    elif not n.startswith("?"): unknown.add(n)
    uc.reg_write(R[0], r & 0xFFFFFFFF)


uc.hook_add(UC_HOOK_CODE, on_call, begin=STUBS, end=STUBS + 0xEFFF)


def go(at):
    try: uc.emu_start(at, BACK)
    except UcError as e: print("\n".join(log)); sys.exit("CRASH: %s at %x (base %x)" % (e, uc.reg_read(UC_ARM_REG_PC), base))
    if errors: print("\n".join(log[-15:])); sys.exit("FAILED: " + errors[0])


def call(fn, *args):
    for r, v in zip(R, args): uc.reg_write(r, v & 0xFFFFFFFF)
    uc.reg_write(UC_ARM_REG_SP, STACKS + 0x3FFF00); uc.reg_write(UC_ARM_REG_LR, BACK | 1)
    go(fn)
    return uc.reg_read(R[0])


def run(t):
    global current
    current, main = t, uc.context_save()
    if t.ctx is None:
        uc.reg_write(R[0], t.a); uc.reg_write(UC_ARM_REG_SP, t.sp); uc.reg_write(UC_ARM_REG_LR, BACK | 1); go(t.fn | 1)
    else: uc.context_restore(t.ctx); go(uc.reg_read(UC_ARM_REG_LR) | 1)      # it slept: on after the call
    t.dead = uc.reg_read(UC_ARM_REG_PC) & ~1 == BACK
    assert t.dead or t.until > now, "the thread stopped somewhere else than in Sleep"
    t.ctx = uc.context_save(); uc.context_restore(main); current = None


def emit(signal, *args):
    """as Qt does it: the slot is found by its name in the program's hand-written meta-object"""
    receiver, slot = links[signal]
    meta = call(u32(u32(receiver)), receiver)
    strings, data = u32(meta + 4), u32(meta + 8)
    say = lambda i: bytes(uc.mem_read(strings + 16 * i + i32(strings + 16 * i + 12), i32(strings + 16 * i + 4))).decode()
    got = []
    for i in range(u32(data + 16)):
        name, argc, at = (u32(data + 4 * (u32(data + 20) + 5 * i + k)) for k in range(3))
        got.append("%s(%s)" % (say(name), ",".join({2: "int"}[u32(data + 4 * (at + 1 + k))] for k in range(argc))))
    a = alloc(16)
    for i, v in enumerate(args): p = alloc(8); w32(p, v); w32(a + 4 + 4 * i, p)
    call(u32(meta + 12), receiver, 0, got.index(slot), a)


def advance(ms, step=50):
    global now
    end = now + ms
    while now < end:
        now += step
        for t in threads:
            if not t.dead and t.until <= now: run(t)
        for i, t in list(timers.items()):
            if t[1] <= now: t[1] = now + t[0]; e = alloc(16); w32(e, i); call(u32(u32(t[2]) + 4 * 6), t[2], e)      # timerEvent is number 6 in QObject's vtable


def boot():
    """the program is started; what an earlier run has left on the disk and on the display stays"""
    global crash_handler
    uc.mem_write(base, b"\0" * ((room + 0xFFF) & ~0xFFF))
    for i in range(struct.unpack_from("<H", exe, pe + 6)[0]):
        vs, va, rs, ro = struct.unpack_from("<4I", exe, opt + struct.unpack_from("<H", exe, pe + 20)[0] + 40 * i + 8)
        uc.mem_write(base + va, exe[ro:ro + min(rs, vs)])
    o = base + struct.unpack_from("<I", exe, opt + 104)[0]
    while u32(o + 12):
        ilt, iat, k = base + (u32(o) or u32(o + 16)), base + u32(o + 16), 0
        while u32(ilt + 4 * k):
            n = cstr(base + u32(ilt + 4 * k) + 2); w32(iat + 4 * k, alloc(32) if n.startswith("?staticMetaObject") else stub(n)); k += 1
        o += 20
    for x in (threads, log, props, links, timers, told, order): x.clear()
    call(base + entry, 0x1000, 0, text('0x00000004 0x000000dd "" "" 0:3:1:0:0x0a:2'), 5)


fails = []


def check(what, ok):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok: fails.append(what)


def in_log(s): return any(s in x for x in log)
def shown(): a, p = Dtd.picture(); return p if a in Dtd.mine() else None


SRC = os.path.join(HERE, "build", "pkg", "qml", "pictures")
PIC = APP + "qml\\pictures\\"
for f in os.listdir(SRC): files[PIC + f] = open(os.path.join(SRC, f), "rb").read()
vid = files[PIC + "apple.vid"]
if STORY == "video-end":                                 # its first 40 pictures: the last block is a shorter one
    at = 16
    for _ in range(2): at += 4 + struct.unpack_from("<I", vid, at)[0]
    last = zlib.decompress(vid[at + 8:at + 4 + struct.unpack_from("<I", vid, at)[0]])[:10 * 19200]; last = struct.pack(">I", len(last)) + zlib.compress(last)
    files[PIC + "apple.vid"] = vid[:12] + struct.pack("<I", 40) + vid[16:at] + struct.pack("<I", len(last)) + last
if STORY == "bad-files": files[PIC + "apple.vid"] = vid[:16] + vid[16:20] + b"\0" * 5000; files[PIC + "grid.png"] = b"no picture"; del files[PIC + "white.png"]; files[PIC + "white.png"] = files[PIC + "colours.png"][:900]


def frames():
    """the pictures of the video, worked out here once more from what tools/make-video.py says about the file: 320 x 240 greys"""
    magic, w, h, fps, block, many = struct.unpack_from("<4s4HI", vid)
    at, now_, i = 20 - 4, 0, 0
    while i < many:
        n = struct.unpack_from("<I", vid, at)[0]; d = zlib.decompress(vid[at + 8:at + 4 + n]); at += 4 + n
        for k in range(0, len(d), w * h // 4):
            now_ ^= int.from_bytes(d[k:k + w * h // 4], "little"); i += 1
            yield b"".join(FOUR[x] for x in now_.to_bytes(w * h // 4, "little"))
FOUR = [bytes((x >> 2 * i & 3) * 85 for i in range(4)) for x in range(256)]
def small(p): return b"".join(p[y * 2560:y * 2560 + 2560:8] for y in range(0, 480, 2))      # every other point of every other row


if STORY == "other-driver": Dtd.version = "11.200"
if STORY == "other-app": Dtd.regs[Dtd.FIRST] = Dtd.regs[Dtd.SECOND] = 0x55500000; Dtd.before = dict(Dtd.regs)
if STORY == "hidden": Dtd.regs[Dtd.ORDER] = 0
OWN = DATA + "display.own"
boot()
check("it reaches the event loop", stopped == "exec")
if STORY == "restarted": files[OWN] = struct.pack("<5I", 0x44504F32, 0x52000000, 0x53000000, 0x51000000, 0x51130000)      # a note is there, but the unit has been restarted meanwhile
advance(1500)
tap = lambda n: emit("asked(int)", n)

if STORY == "start":
    check("application object, HMI, then the QML", [x.split()[0] for x in order if x.split()[0] in ("app", "hmi", "source")] == ["app", "hmi", "source"])
    emit("frameSwapped()"); advance(3000)
    check("the screen knows its place", [props[k] for k in ("safeX", "safeY", "safeWidth", "safeHeight", "freeY", "layoutState")] == [8, 320, 748, 576, 499, 3])
    told.clear(); emit("fullScreenAsked()"); check("full screen", told == ["requestFullScreenView"])
    check("nothing was written to the display, its driver was not even opened", Dtd.writes == 0 and "DTD1:" not in handles.values())
    check("the log is in its own folder", len(files.get(DATA + "view.log", b"")) > 500)
elif STORY == "pictures":
    for i, f in enumerate(("grid", "colours", "white"), 1):  # one after the other, without taking it off
        tap(i); advance(400)
        want = Image.open(io.BytesIO(files[PIC + f + ".png"])).convert("RGBA").tobytes("raw", "BGRA")
        check("%s: every point of it is on the driver display" % f, shown() == want and props["now"] == i and Dtd.regs[Dtd.FIRST] == Dtd.regs[Dtd.SECOND] and OWN in files)
    n = Dtd.writes; advance(5000); check("it stays, and nothing more is written", shown() == want and Dtd.writes == n)
    check("the log says which unit it is", in_log("version %s, as on an IHU %s" % (Dtd.version, UNIT)))
    tap(3); advance(400); check("tapped again: the car's own is back, our memory and the note are gone", Dtd.car() and OWN not in files and props["now"] == 0)
    tap(1); advance(400); check("and it can be shown again", props["now"] == 1 and shown())
elif STORY == "video":
    known = {}
    for i, p in zip(range(500), frames()): known.setdefault(p, []).append(i)
    tap(4); t0 = now; order_, wrong = [], 0
    for _ in range(300):                                 # 12 seconds, looked at every 40 ms
        advance(40, 5); p = shown()
        if p is None: continue
        i = known.get(small(p)); due = (now - t0) * 30 / 1000
        if not i or min(abs(x - due) for x in i) > 6: wrong += 1
        else: order_.append(min(i, key=lambda x: abs(x - due)))
    check("each picture is one of the video's, at its time (%d looked at, the last is number %d)" % (len(order_), order_[-1]), not wrong and len(order_) > 290 and 340 < order_[-1] < 365)
    a = struct.unpack("<307200I", shown()); g = [x & 255 for x in a]
    check("grey only, and the points between are the middle of their neighbours", all(x == 0xFF000000 + (x & 255) * 0x10101 for x in a) and all(g[y * 640 + x] == (g[y * 640 + x - 1] + g[y * 640 + x + 1]) // 2 for y in range(0, 480, 2) for x in range(1, 639, 2))
          and all(g[y * 640 + x] == (g[y * 640 - 640 + x] + g[y * 640 + 640 + x]) // 2 for y in range(1, 479, 2) for x in range(640)))
    if "--save" in sys.argv: Image.frombytes("RGB", (640, 480), shown(), "raw", "BGRX").save(os.path.join(HERE, "build", "video.png"))
    tap(1); advance(400); check("a picture instead", props["now"] == 1 and shown() == Image.open(io.BytesIO(files[PIC + "grid.png"])).convert("RGBA").tobytes("raw", "BGRA"))
    tap(4); advance(400, 5); check("the video again, from its beginning", known[small(shown())][0] < 15)
elif STORY == "video-file":
    at, sizes = 16, []
    while at < len(vid): sizes.append(struct.unpack_from("<I", vid, at)[0]); at += 4 + sizes[-1]
    check("all of the video can be unpacked, to its end: 6573 pictures", sum(1 for _ in frames()) == 6573 and at == len(vid))
    check("its largest block, %d bytes, fits into the program's room" % max(sizes), max(sizes) <= 262144)
elif STORY == "video-end":
    tap(4); advance(1000, 5); check("it plays", props["now"] == 4 and not Dtd.car())
    advance(800, 5); check("at its end the car's own is back", Dtd.car() and props["now"] == 0 and not props.get("note") and OWN not in files and in_log("40 of 40 pictures"))
elif STORY in ("stop", "leave", "drives"):
    for what in (1, 4):
        tap(what); advance(1000, 10); check("%d is shown" % what, props["now"] == what and not Dtd.car())
        if STORY == "stop": tap(what)
        elif STORY == "leave": emit("notifyWillSetWidgetState()")
        else: call(u32(u32(hu) + 8), hu, 3, 1)
        advance(400, 10); check("the car's own is back at once", Dtd.car() and props["now"] == 0 and OWN not in files)
        n = Dtd.writes
        if STORY == "drives": tap(what); advance(1000, 10); check("nothing while it drives", Dtd.writes == n and props["drives"] == 1); call(u32(u32(hu) + 8), hu, 0, 0); advance(400); check("it stands again", props["drives"] == 0)
elif STORY == "died":
    tap(4); advance(1000, 10); check("the video plays", not Dtd.car())
    boot(); advance(1500); Dtd.pieces.clear()
    check("the log of the run before is kept", b"apple.vid" in files.get(DATA + "view.1.log", b""))
    check("the next start puts the car's own back", Dtd.car() and OWN not in files and in_log("put back: done"))
elif STORY == "restarted": check("nothing is written when the display has the car's own already", Dtd.writes == 0 and OWN not in files)
elif STORY == "crash":
    tap(4); advance(1000, 10); check("the video plays", not Dtd.car())
    rec, ctx, info = alloc(80), alloc(400), alloc(8)
    w32(rec, 0xE06D7363, 0, 0, 0x1234, 0); w32(info, rec, ctx); n = Dtd.writes; call(crash_handler, info); check("another program's exception is no crash", Dtd.writes == n)
    w32(rec, 0xC0000005, 0, 0, 0x1234, 2, 0, 0x5678); call(crash_handler, info)
    check("a crash: the car's own is back before the program ends", Dtd.regs == Dtd.before and in_log("[crash] code c0000005 at 1234"))
    advance(1000); check("if it lives on, the video ends", Dtd.car() and OWN not in files); n = Dtd.writes
    tap(1); advance(1000); check("and nothing more is shown", Dtd.writes == n)
elif STORY == "hidden":
    uc.mem_write(VIDEO, b"\x11" * 1000)
    tap(1); advance(500); check("the plane is put on the display", Dtd.shows == 1 and Dtd.regs[Dtd.ORDER] == 0x20 and shown())
    tap(1); advance(500); check("and left black", Dtd.car() and bytes(uc.mem_read(VIDEO, 1000)) == bytes(1000))
elif STORY == "taken":
    tap(1); advance(500)
    Dtd.regs[Dtd.FIRST], Dtd.regs[Dtd.SECOND] = Dtd.CARS; advance(300)
    check("taken back once: ours again", Dtd.regs[Dtd.FIRST] in Dtd.mine())
    for _ in range(3): Dtd.regs[Dtd.FIRST], Dtd.regs[Dtd.SECOND] = Dtd.CARS; advance(300)
    advance(300); check("again and again: the car keeps it: %s" % props["note"], Dtd.car() and props["now"] == 0 and "took" in props["note"])
elif STORY in ("other-app", "other-driver", "small", "no-note", "no-memory", "bad-files"):
    for what in (1, 3, 4) if STORY == "bad-files" else (1, 4):
        tap(what); advance(1500, 10)
        ours = STORY == "bad-files"                      # the video begins with a black picture only once its first block could be read
        check("%d: nothing of ours is shown: %s" % (what, props["note"]), Dtd.writes == 0 and Dtd.car() and props["note"] and props.get("now", 0) == 0 and OWN not in files and (not ours or "cannot be read" in props["note"]))
    if STORY == "bad-files": tap(2); advance(500); check("a good one still works, and the message is gone", props["now"] == 2 and shown() and props["note"] == "")
elif STORY == "noqml": check("Rescue.qml comes", sources[-1].endswith("Rescue.qml"))

other = [w for w in written if not w.lower().startswith(DATA.lower()[:-1])]
check("written to: its own folder only %s" % (other[:3] or ""), not other)
check("no call without a stand-in %s" % (sorted(unknown) or ""), not unknown)
if "-v" in sys.argv: print("\n".join(log))
sys.exit("FAILED: %s" % fails if fails else 0)
