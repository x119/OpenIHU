"""The head-unit toolchain, driven from Python with zig.

Compiles and links Windows CE 7 Thumb-2 programs with zig's bundled clang,
lld-link, dlltool and ar: the compiler flags, the import-thunk scheme and the
post-link fix-ups that the unit's loader needs (from the SDK's crt, include, spec
and tools folders). Runs on Windows with no make. Everything it generates goes
under the build folder."""
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FLOAT_T = {"float", "GLfloat", "GLclampf", "EGLfloat"}


def zig(tool):
    try:
        import ziglang  # noqa: F401
    except ImportError:
        sys.exit("zig is missing: pip install ziglang")
    return [sys.executable, "-m", "ziglang", tool]


def run_rsp(tool, args, cwd):
    """runs a tool with its arguments in a response file (Windows command lines are short)"""
    os.makedirs(cwd, exist_ok=True)
    rsp = os.path.join(cwd, "args.rsp")
    with open(rsp, "w") as f:
        f.write("\n".join('"%s"' % a.replace("\\", "/") for a in args))
    subprocess.check_call(tool + ["@" + rsp], cwd=cwd)


def parse_spec(paths):
    funcs, dll = [], None
    for path in paths:
        for ln in open(path):
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            if ln.startswith("@dll"):
                dll = ln.split()[1]
                continue
            m = re.match(r"(.+?)\b(\w+)\s*\((.*)\)\s*;$", ln)
            if not m:
                sys.exit("bad spec line: " + ln)
            args = m.group(3).strip()
            funcs.append((dll, m.group(1).strip(), m.group(2),
                          [] if args in ("", "void") else [a.strip() for a in args.split(",")]))
    return funcs


def is_float(a):
    t = a.replace("const", "").strip()
    return "*" not in t and t.split()[0] in FLOAT_T


THUNK = """  .section .text$thk_{n},"xr",one_only,"{sym}"
  .globl "{sym}"
  .p2align 2
  .thumb_func
"{sym}":
  ldr.w r12, 1f
  ldr.w pc, [r12]
  .p2align 2
1: .word "__imp_{imp}"
"""


class Ihu:
    def __init__(self, sdk, out):
        self.sdk, self.out = sdk, out
        self.inc = os.path.join(out, "inc")
        self.lib = os.path.join(out, "lib")
        os.makedirs(self.inc, exist_ok=True)
        os.makedirs(self.lib, exist_ok=True)
        # The IHU 3.0 has a Cortex-A9 (R-Car H1), the 3.2 a Cortex-A15 (H2). The A9 has no sdiv/udiv and no VFPv4: a program
        # with one of those ends there with "invalid instruction". The A15 runs everything made for the A9.
        # Without NEON and the upper 16 registers: that a unit keeps those when it switches threads is not known. It has to be said
        # here: next to -mcpu the compiler does not listen to -mfpu. tests/names.py looks at what came out.
        target = ["-target", "thumb-windows-msvc", "-mcpu=cortex_a9-neon-d32", "-nostdlib"]
        self.cc = zig("cc") + target
        self.cxx = zig("c++") + target
        # zig's driver does not know -mno-movt, so it goes to clang directly
        self.cflags = ["-mthumb", "-mfpu=vfpv3-d16", "-mno-unaligned-access", "-fno-vectorize", "-fno-slp-vectorize",
                       "-Xclang", "-target-feature", "-Xclang", "+no-movt", "-O2", "-ffreestanding", "-fno-builtin",
                       "-fno-stack-protector", "-mno-stack-arg-probe", "-fshort-wchar", "-Wno-unused-function", "-Wno-macro-redefined",
                       "-I", self.inc, "-I", os.path.join(sdk, "include")]
        self.cxxflags = ["-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics"]
        self.libs = {}

    def _asm(self, name, text):
        s = os.path.join(self.lib, name + ".s")
        obj = os.path.join(self.lib, name + ".o")
        open(s, "w").write(".syntax unified\n.thumb\n" + text)
        subprocess.check_call(self.cc + ["-c", s, "-o", obj])
        return obj

    def _implib(self, dll, names, data, group=""):
        d = os.path.join(self.lib, group + dll + ".def")
        open(d, "w").write("LIBRARY %s\nEXPORTS\n" % dll + "".join("  %s%s\n" % (n, " DATA" if data else "") for n in names))
        lib = os.path.join(self.lib, group + os.path.splitext(dll)[0] + (".cxx.lib" if data else ".lib"))
        subprocess.check_call(zig("dlltool") + ["-m", "arm", "-d", d, "-l", lib])
        return lib

    def imports(self, name, specs, prelude=""):
        """C imports from .spec files: a header that routes each call through a thunk, the thunks, an import lib"""
        funcs = parse_spec(specs)
        H = ["/* generated from %s - do not edit */" % ", ".join(os.path.basename(s) for s in specs), "#pragma once", prelude]
        for dll, ret, fn, alist in funcs:
            if any(is_float(a) for a in alist):
                sys.exit("%s takes a float: float arguments are not supported here" % fn)
            H.append("%s ihu_x_%s(%s);" % (ret, fn, ", ".join(alist) or "void"))
            H.append("#define %s ihu_x_%s" % (fn, fn))
        open(os.path.join(self.inc, "imports_%s.h" % name), "w").write("\n".join(H) + "\n")
        dlls = {}
        for dll, _, fn, _ in funcs:
            dlls.setdefault(dll, []).append(fn)
        libs = [self._implib(dll, fns, False) for dll, fns in dlls.items()]
        libs.append(self._asm("thunks_" + name, "".join(THUNK.format(n=f[2], sym="ihu_x_" + f[2], imp=f[2]) for f in funcs)))
        self.libs[name] = libs

    def cxx_imports(self, name, path):
        """C++ imports: MSVC-mangled names grouped under '@dll NAME'; a line ending in ' data' is a variable.
        '@late NAME' instead of '@dll NAME': not in the program's import table, so the program starts without
        that DLL. Each name gets an empty slot, and "late_<NAME>" is a table {slot, name}... for filling them."""
        groups, cur, late = {}, None, set()
        for ln in open(path):
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            if ln.startswith(("@dll", "@late")):
                cur = ln.split()[1]
                groups.setdefault(cur, [])
                if ln.startswith("@late"):
                    late.add(cur)
                continue
            groups[cur].append(ln)
        libs, text, slots = [], "", ""
        for dll, names in groups.items():
            syms = [n.split()[0] for n in names]
            if dll in late:
                tag = "late_" + os.path.splitext(dll)[0]
                slots += '.section .data,"dw"\n.p2align 2\n.globl %s\n%s:\n' % (tag, tag)
                slots += "".join('  .word "__imp_%s"\n  .word %s_n%d\n' % (s, tag, i) for i, s in enumerate(syms)) + "  .word 0\n  .word 0\n"
                slots += "".join('.globl "__imp_%s"\n"__imp_%s": .word 0\n' % (s, s) for s in syms)
                slots += "".join('%s_n%d: .asciz "%s"\n' % (tag, i, s) for i, s in enumerate(syms))
            else:
                libs.append(self._implib(dll, syms, True, name + "_"))
            for i, n in enumerate(names):
                if n.endswith(" data"):
                    continue                      # reached through __imp_ by hand (see qt_min.h)
                text += THUNK.format(n="%s_%d" % (re.sub(r"\W", "_", dll), i), sym=n, imp=n)
        libs.append(self._asm("thunks_" + name, text + slots))
        self.libs[name] = libs

    def link(self, exe_name, objs, libnames):
        crt = []
        for path in [os.path.join(self.sdk, "crt", s) for s in ("crt0.c", "ihulib.c", "entry.s")] + [os.path.join(HERE, "divide.s")]:
            obj = os.path.join(self.lib, os.path.basename(path).replace(".", "_") + ".o")
            flags = [] if path.endswith(".s") else self.cflags
            subprocess.check_call(self.cc + flags + ["-c", path, "-o", obj])
            crt.append(obj)
        exe = os.path.join(self.out, exe_name)
        libs = [l for n in libnames for l in self.libs[n]]
        run_rsp(zig("lld-link"), ["/machine:arm", "/filealign:0x1000", "/subsystem:windows", "/entry:ihu_arm_entry",
                                  "/nodefaultlib", "/base:0x10000", "/merge:.rdata=.data", "/opt:ref",
                                  "/out:" + exe] + objs + crt + libs, self.out)
        subprocess.check_call([sys.executable, os.path.join(self.sdk, "tools", "ihu-cefix.py"), exe],
                              stdout=subprocess.DEVNULL)
        check(exe)
        return exe


def pe_info(path):
    """(base relocation types used, {dll: [imported names]}) of a PE file"""
    b = open(path, "rb").read()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec, optsz = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    opt = pe + 24
    secs = [struct.unpack_from("<8sIIII", b, opt + optsz + 40 * i) for i in range(nsec)]

    def off(rva):
        for _, vs, va, rs, ro in secs:
            if va <= rva < va + max(vs, rs):
                return rva - va + ro
        raise ValueError("rva %x is in no section" % rva)

    def cstr(o):
        return b[o:b.index(b"\0", o)].decode("latin-1")
    imports = {}
    imp_rva = struct.unpack_from("<I", b, opt + 96 + 8)[0]
    o = off(imp_rva) if imp_rva else None
    while o is not None:
        ilt, _, _, name, iat = struct.unpack_from("<IIIII", b, o)
        o += 20
        if not name:
            break
        t, names = off(ilt or iat), []
        while True:
            v = struct.unpack_from("<I", b, t)[0]
            t += 4
            if not v:
                break
            names.append("#%d" % (v & 0xFFFF) if v >> 31 else cstr(off(v) + 2))
        imports.setdefault(cstr(off(name)), []).extend(names)
    types = set()
    rel_rva, rel_size = struct.unpack_from("<II", b, opt + 96 + 8 * 5)
    o, end = (off(rel_rva), off(rel_rva) + rel_size) if rel_rva else (0, 0)
    while o < end:
        _, size = struct.unpack_from("<II", b, o)
        if size < 8:
            break
        for i in range((size - 8) // 2):
            types.add(struct.unpack_from("<H", b, o + 8 + 2 * i)[0] >> 12)
        o += size
    return types, imports, struct.unpack_from("<I", b, opt + 16)[0]


def newer_than_a9(path):
    """addresses of the instructions in a Thumb-2 program that a Cortex-A9 does not have: sdiv, udiv, vfma and its kin"""
    b = open(path, "rb").read()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    nsec, optsz = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    found = []
    for i in range(nsec):
        at = pe + 24 + optsz + 40 * i
        vs, va, rs, ro = struct.unpack_from("<IIII", b, at + 8)
        if not struct.unpack_from("<I", b, at + 36)[0] & 0x20000000:      # holds no code
            continue
        o, end = ro, ro + min(vs, rs) - 3
        while o < end:
            h, l = struct.unpack_from("<HH", b, o)
            if h >> 11 < 0x1D:                                            # a 16-bit instruction
                o += 2
                continue
            # registers 13 and 15 are not allowed in a division: that is data between the functions
            divide = h & 0xFFD0 == 0xFB90 and l & 0xF0F0 == 0xF0F0 and not {h & 15, l >> 8 & 15, l & 15} & {13, 15}
            fused = h & 0xFFB0 in (0xEEA0, 0xEE90) and l & 0x0E10 == 0x0A00
            if divide or fused:
                found.append(va + o - ro)
            o += 4
    return found


def check(exe):
    """what the unit's loader needs: only HIGHLOW relocations, no compiler helper imports, an ARM entry point.
    And what the processor of an IHU 3.0 needs: no instruction that it does not have"""
    types, imports, entry = pe_info(exe)
    bad = sorted(t for t in types if t not in (0, 3))          # ABSOLUTE padding, HIGHLOW
    helpers = [n for v in imports.values() for n in v if n.startswith("__")]
    for dll, names in imports.items():
        print("  imports %-18s %3d" % (dll, len(names)))
    if bad or helpers or entry & 1:
        sys.exit("%s FAILED the IHU checks: relocation types %s, helper imports %s, entry %x" % (exe, bad, helpers, entry))
    late = newer_than_a9(exe)
    if late:
        sys.exit("%s FAILED: the Cortex-A9 of an IHU 3.0 lacks the instructions at %s" % (exe, ", ".join("%x" % a for a in late[:8])))
    print("  ok %s (%d kB)" % (os.path.basename(exe), os.path.getsize(exe) // 1024))
