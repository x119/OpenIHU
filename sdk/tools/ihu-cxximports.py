#!/usr/bin/env python3
"""OpenIHU SDK - import libs + CE-safe thunks for C++ (mangled) exports.

Input: a list of MSVC-mangled export names grouped by '@dll NAME' (take the
names from your unit's own DLL export tables, e.g. llvm-readobj --coff-exports).
Output: <lib>/<name>.lib per DLL and <lib>/libihu_<base>.a with one thunk per
symbol, defined under the mangled name itself so C++ calls bind to it (the
import libs list the names as DATA so they only provide __imp_ symbols).
"""
import os, subprocess, sys, tempfile, argparse
ap = argparse.ArgumentParser(); ap.add_argument('spec'); ap.add_argument('--lib', required=True)
ap.add_argument('--tmp', help='keep the work files here (default: a private temporary folder)'); o = ap.parse_args()
base = os.path.splitext(os.path.basename(o.spec))[0]
groups, cur = {}, None
for ln in open(o.spec):
    ln = ln.strip()
    if not ln or ln.startswith('#'): continue
    if ln.startswith('@dll'): cur = ln.split()[1]; groups[cur] = []; continue
    groups[cur].append(ln)
auto = tempfile.TemporaryDirectory()  # removed on exit
os.makedirs(o.lib, exist_ok=True); tmp = os.path.join(o.tmp or auto.name, base); os.makedirs(tmp, exist_ok=True)
libs, objs = [], []
for dll, names in groups.items():
    d = os.path.join(tmp, dll + '.def')
    open(d, 'w').write('LIBRARY %s\nEXPORTS\n' % dll + ''.join('  %s DATA\n' % n for n in names))
    lib = os.path.join(o.lib, os.path.splitext(dll)[0] + '.lib')
    subprocess.check_call(['llvm-dlltool', '-m', 'arm', '-d', d, '-l', lib]); libs.append(lib)
    for i, n in enumerate(names):
        s = os.path.join(tmp, '%s_%d.s' % (dll, i))
        open(s, 'w').write('\n'.join(['.syntax unified', '.thumb', '.text', '.globl "%s"' % n, '.p2align 2',
            '.thumb_func', '"%s":' % n, '  ldr.w r12, 1f', '  ldr.w pc, [r12]', '  .p2align 2',
            '1: .word "__imp_%s"' % n, '']))
        ob = s[:-2] + '.o'
        subprocess.check_call(['clang', '--target=thumbv7-pc-windows-msvc', '-c', s, '-o', ob]); objs.append(ob)
ar = os.path.join(o.lib, 'libihu_%s.a' % base)
if os.path.exists(ar): os.remove(ar)
subprocess.check_call(['llvm-ar', 'rcs', ar] + objs)
print('%s: %d symbols, libs: %s' % (base, len(objs), ' '.join(os.path.basename(l) for l in libs)))
