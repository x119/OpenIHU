#!/usr/bin/env python3
"""OpenIHU SDK - sanity checks a built .exe/.dll before it goes near the car:
  * only HIGHLOW (and ABSOLUTE padding) base relocations - CE7 rejects MOV32
  * no imports of compiler runtime helpers (__rt_sdiv, __stoi64, ...), which
    use the softfp ABI or are missing on the IHU
  * lists the DLLs/functions it imports, so you can check them against your unit
"""
import struct, sys, subprocess

def main(p):
    out = subprocess.run(['llvm-readobj', '--coff-basereloc', '--coff-imports', p],
                         capture_output=True, text=True, check=True).stdout
    bad = [l.strip() for l in out.splitlines() if 'Type:' in l and 'HIGHLOW' not in l and 'ABSOLUTE' not in l]
    imps, cur = {}, None
    for l in out.splitlines():
        l = l.strip()
        if l.startswith('Name:'):
            cur = l.split(':', 1)[1].strip(); imps.setdefault(cur, [])
        elif l.startswith('Symbol:') and cur:
            imps[cur].append(l.split(':', 1)[1].strip().split(' ')[0])
    helpers = [s for v in imps.values() for s in v if s.startswith('__')]
    ok = True
    if bad:
        ok = False; print('ihu-check: FAIL unsupported relocations:', sorted(set(bad)))
    if helpers:
        ok = False; print('ihu-check: FAIL runtime helper imports:', helpers)
    for k, v in imps.items():
        print('ihu-check: imports %-14s %d functions: %s' % (k, len(v), ' '.join(v)))
    print('ihu-check: %s %s' % ('OK' if ok else 'FAILED', p))
    sys.exit(0 if ok else 1)

if __name__ == '__main__':
    main(sys.argv[1])
