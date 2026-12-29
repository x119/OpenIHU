#!/usr/bin/env python3
"""Build Display Sample.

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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ihu"))
import manifest  # noqa: E402
import toolchain  # noqa: E402

SDK, OUT, SRC = (os.path.normpath(os.path.join(HERE, *p)) for p in (("..", ".."), ("build",), ("src",)))      # SDK: this sample lies in its samples folder
CONF = manifest.read_conf(os.path.join(HERE, "app.conf"))


def program():
    out = os.path.join(OUT, "ihu")
    shutil.rmtree(out, ignore_errors=True)                 # always all of it: an old object of another processor must not stay
    os.makedirs(out)
    tc = toolchain.Ihu(SDK, out)
    tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec"), os.path.join(HERE, "ihu", "coredll_more.spec")])
    tc.cxx_imports("qt", os.path.join(SRC, "qt.imports"))
    flags = ["-ffile-prefix-map=%s=." % HERE, "-Wall", '-DAPP_NAME=L"%s"' % CONF["ApplicationName"], '-DAPP_VERSION=L"%s"' % CONF["VersionName"]]
    objs = []
    for f in ("main.cpp", "shell.cpp", "show.c", "display.c"):
        objs.append(os.path.join(out, os.path.splitext(f)[0] + ".o"))
        cc = tc.cxx + tc.cflags + tc.cxxflags if f.endswith(".cpp") else tc.cc + tc.cflags
        subprocess.check_call(cc + flags + ["-c", "-o", objs[-1], os.path.join(SRC, f)])
    return tc.link(CONF["ViewProcess"], objs, ["coredll", "qt"])   # stops when the program would not run on an IHU 3.0


def package():
    exe = program()
    pkg = os.path.join(OUT, "pkg")
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "qml"), os.path.join(pkg, "qml"))
    for f in glob.glob(os.path.join(HERE, "assets", "*.png")) + [exe, os.path.join(HERE, "LICENSE")]:
        shutil.copy(f, pkg)
    os.makedirs(os.path.join(pkg, "licenses"))
    shutil.copy(os.path.join(SDK, "LICENSE"), os.path.join(pkg, "licenses", "openihu.txt"))
    shutil.copy(os.path.join(HERE, "licenses", "GPL-3.0.txt"), os.path.join(pkg, "licenses"))      # src/display.c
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
