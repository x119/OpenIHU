#!/usr/bin/env python3
"""Build Internet Sample.

  python build.py package    build/pkg: the app folder as it sits on the unit
  python build.py car <XX>   the same, then build/car/*.vbf for a USB stick. XX = two version letters that no VBF with part
                             number 31667039 had before on that car, whichever app it was. Never AA or AB.

Needs Python 3.9 or later and `pip install ziglang`."""
import glob
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ihu"))
import manifest  # noqa: E402
import toolchain  # noqa: E402

SDK, OUT, SRC = (os.path.normpath(os.path.join(HERE, *p)) for p in (("..", ".."), ("build",), ("src",)))      # SDK: this sample lies in its samples folder
BR = os.path.join(HERE, "third_party", "bearssl")
BEARSSL = ["-I", os.path.join(HERE, "ihu", "libc"), "-I", os.path.join(BR, "inc")]
CONF = manifest.read_conf(os.path.join(HERE, "app.conf"))


def bearssl(tc):
    """BearSSL's objects, in a folder of their own: they are only made anew when their source or toolchain.py has changed"""
    out = os.path.join(OUT, "bearssl")
    os.makedirs(out, exist_ok=True)
    flags = tc.cflags + BEARSSL + ["-w", "-DBR_USE_WIN32_RAND=0", "-DBR_USE_WIN32_TIME=0", "-DBR_USE_UNIX_TIME=0", "-DBR_USE_URANDOM=0", "-DBR_USE_GETENTROPY=0",
                                   "-DBR_LE_UNALIGNED=0", "-DBR_BE_UNALIGNED=0", "-I", os.path.join(BR, "src")]
    objs, todo = [], []
    for src in sorted(glob.glob(os.path.join(BR, "src", "**", "*.c"), recursive=True)):
        objs.append(os.path.join(out, os.path.splitext(os.path.basename(src))[0] + ".o"))
        if not os.path.isfile(objs[-1]) or max(os.path.getmtime(src), os.path.getmtime(toolchain.__file__), os.path.getmtime(__file__)) > os.path.getmtime(objs[-1]):
            todo.append((src, objs[-1]))
    if todo:
        print("compiling %d files of BearSSL, only this time" % len(todo), flush=True)
    with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        list(pool.map(lambda t: subprocess.check_call(tc.cc + flags + ["-c", "-o", t[1], t[0]]), todo))
    return objs


def program():
    out = os.path.join(OUT, "ihu")
    shutil.rmtree(out, ignore_errors=True)                 # always all of it: an old object of another processor must not stay
    os.makedirs(out)
    tc = toolchain.Ihu(SDK, out)
    tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec"), os.path.join(HERE, "ihu", "coredll_more.spec")])
    tc.imports("ws2", [os.path.join(HERE, "ihu", "ws2.spec")])
    tc.cxx_imports("qt", os.path.join(SRC, "qt.imports"))
    flags = ["-ffile-prefix-map=%s=." % HERE, "-Wall", '-DAPP_NAME=L"%s"' % CONF["ApplicationName"], '-DAPP_VERSION=L"%s"' % CONF["VersionName"]]
    objs = []
    for f in ("main.cpp", "shell.cpp", "internet.c", "tls.c"):
        objs.append(os.path.join(out, os.path.splitext(f)[0] + ".o"))
        cc = tc.cxx + tc.cflags + tc.cxxflags if f.endswith(".cpp") else tc.cc + tc.cflags + BEARSSL + ["-I", os.path.join(HERE, "ihu"), "-Wframe-larger-than=3900"]
        subprocess.check_call(cc + flags + ["-c", "-o", objs[-1], os.path.join(SRC, f)])
    return tc.link(CONF["ViewProcess"], objs + bearssl(tc), ["coredll", "ws2", "qt"])   # stops when the program would not run on an IHU 3.0


def package():
    exe = program()
    pkg = os.path.join(OUT, "pkg")
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "qml"), os.path.join(pkg, "qml"))
    for f in glob.glob(os.path.join(HERE, "assets", "*.png")) + [exe] + [os.path.join(HERE, f) for f in ("LICENSE", os.path.join("content", "cacert.pem"))]:
        shutil.copy(f, pkg)
    shutil.copytree(os.path.join(HERE, "licenses"), os.path.join(pkg, "licenses"))
    manifest.write_manifest(CONF, os.path.join(pkg, "ManifestFile.ini"))
    print("package folder", pkg)
    return pkg


def car(letters):
    if not re.fullmatch("[A-Z]{2}", letters) or letters in ("AA", "AB"):
        sys.exit("two capital letters, not AA or AB")
    pkg, out = package(), os.path.join(OUT, "car")
    lzss = os.path.join(OUT, "lzss.exe" if os.name == "nt" else "lzss")
    subprocess.check_call(toolchain.zig("cc") + ["-O2", "-w", "-o", lzss, os.path.join(HERE, "tools", "lzss.c")])
    shutil.rmtree(out, ignore_errors=True)
    subprocess.check_call([sys.executable, os.path.join(HERE, "tools", "deploy-vbf.py"), "pack", pkg, out, "--lzss", lzss,
                           "--sw-version", letters, "--app-version", CONF["VersionName"]])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["package"]: package()
    elif len(a) == 2 and a[0] == "car": car(a[1])
    else: sys.exit(__doc__)
