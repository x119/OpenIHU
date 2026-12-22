#!/usr/bin/env python3
"""OpenIHU SDK - autostart hook.

Adds a tiny entry-point detour to a copy of one of YOUR unit's own \\SD2\\APL
programs (default suggestion: WatchDog.exe, started last by Startup.exe on
every boot). The detour calls CreateProcessW(<launch>) once and then jumps to
the program's original entry point, so the program itself runs unchanged.

    ihu-autostart-patch.py WatchDog.exe WatchDog.patched.exe \\
        --launch '\\SD2\\APL\\OpenIHU\\ihuboot.exe'

How: a new PE section '.oihu' holds the ARM stub, the UTF-16 path, and a copy
of the import directory plus one extra COREDLL.dll descriptor that imports
CreateThread and CreateProcessW by name. The launch happens on a new thread. Everything in the stub is PC-relative, so it needs no
base relocations. The contents of the original sections are not changed, but
.reloc moves up behind the new section. A signature is dropped, since any edit
makes it invalid.

The SDK never ships patched Volvo files: run this on your own copy.
"""
import argparse, os, struct, subprocess, sys, tempfile

def align(x, a):
    return (x + a - 1) & ~(a - 1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--launch', default='\\SD2\\APL\\OpenIHU\\ihuboot.exe')
    ap.add_argument('--delay', type=int, default=20, help='seconds to wait before launching (default 20)')
    o = ap.parse_args()
    if os.path.exists(o.dst) and os.path.samefile(o.src, o.dst): sys.exit('output must be a new file')
    d = bytearray(open(o.src, 'rb').read())
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    assert d[pe:pe + 4] == b'PE\0\0', 'not a PE file'
    machine, nsec = struct.unpack_from('<HH', d, pe + 4)
    assert machine in (0x1c0, 0x1c2), 'not an ARM/Thumb WinCE binary'
    optsz = struct.unpack_from('<H', d, pe + 20)[0]
    opt = pe + 24
    assert struct.unpack_from('<H', d, opt)[0] == 0x10b
    entry = struct.unpack_from('<I', d, opt + 16)[0]
    secal, filal = struct.unpack_from('<II', d, opt + 32)
    hdrsz = struct.unpack_from('<I', d, opt + 60)[0]
    imp_rva, imp_sz = struct.unpack_from('<II', d, opt + 96 + 8)
    so = opt + optsz
    secs = [struct.unpack_from('<8sIIIIIIHHI', d, so + 40 * i) for i in range(nsec)]
    if any(s[0].rstrip(b'\0') == b'.oihu' for s in secs):
        sys.exit('already patched')
    if so + 40 * (nsec + 1) > min(s[4] for s in secs if s[4]):
        sys.exit('no room for another section header')

    def rva2off(r):
        for s in secs:
            if s[2] <= r < s[2] + max(s[1], s[3]):
                return s[4] + r - s[2]
        raise ValueError(hex(r))

    # copy the existing import descriptors (without the terminator)
    descs = []
    off = rva2off(imp_rva)
    while True:
        blk = bytes(d[off:off + 20])
        if len(blk) < 20: sys.exit('import table has no end: damaged file')
        if blk == b'\0' * 20:
            break
        descs.append(blk); off += 20

    # The CE loader will not map a section placed after a discardable one
    # (.reloc), so the new section goes in front of any trailing discardable
    # sections, which are moved up behind it.
    k = nsec
    while k > 0 and secs[k - 1][9] & 0x02000000:
        k -= 1
    if k == nsec:
        last = max(secs, key=lambda s: s[2])
        sec_rva = align(last[2] + max(last[1], last[3]), secal)
    else:
        sec_rva = secs[k][2]
    sec_off = secs[k][4] if k < nsec else align(len(d), filal)
    path16 = (o.launch + '\0').encode('utf-16le')
    hw = ', '.join('0x%04x' % struct.unpack_from('<H', path16, i)[0] for i in range(0, len(path16), 2))
    old = '\n'.join('  .byte ' + ', '.join('0x%02x' % b for b in blk) for blk in descs)
    thumb_entry = entry & 1
    asm = f"""
.syntax unified
.arm
.text
.set SECRVA, {sec_rva:#x}
.set ORIGENTRY, {entry:#x}
start:
  @ entry detour: start a thread that launches the program, then run the
  @ original entry. CreateProcessW is not called on the entry thread itself
  @ because it deadlocks there on CE7 (the new process waits on the loader).
  push {{r0-r3, lr}}
  sub sp, sp, #12
  mov r0, #0
  str r0, [sp, #0]          @ dwCreationFlags
  str r0, [sp, #4]          @ lpThreadId
  mov r1, #0                @ stack size
  adr r2, thread            @ start address (ARM)
  mov r3, #0                @ parameter
  ldr r12, iat_ct
  cmp r12, #0
  blxne r12                 @ CreateThread(0, 0, thread, 0, 0, 0)
  add sp, sp, #12
  pop {{r0-r3, lr}}
  ldr r12, entry_off
back:
  add r12, pc, r12
  bx r12
thread:
  push {{r4, lr}}
  ldr r0, delay_ms
  ldr r12, iat_sl
  cmp r12, #0
  blxne r12                 @ Sleep(delay): let the host finish starting first
  sub sp, sp, #40           @ 6 stack args + PROCESS_INFORMATION (16)
  mov r0, #0
  str r0, [sp, #0]
  str r0, [sp, #4]
  str r0, [sp, #8]
  str r0, [sp, #12]
  str r0, [sp, #16]
  add r1, sp, #24
  str r1, [sp, #20]
  adr r0, path
  mov r1, #0
  mov r2, #0
  mov r3, #0
  ldr r12, iat_cp
  cmp r12, #0
  blxne r12                 @ CreateProcessW(path, 0, 0, 0, 0, 0, 0, 0, 0, &pi)
  add sp, sp, #40
  mov r0, #0
  pop {{r4, pc}}
delay_ms: .word {o.delay * 1000}
entry_off: .word ORIGENTRY - (SECRVA + (back - start) + 8)
path: .hword {hw}
.p2align 2
iat_cp: .word SECRVA + (hn_cp - start)
iat_ct: .word SECRVA + (hn_ct - start)
iat_sl: .word SECRVA + (hn_sl - start)
  .word 0
ilt_cp: .word SECRVA + (hn_cp - start)
  .word SECRVA + (hn_ct - start)
  .word SECRVA + (hn_sl - start)
  .word 0
hn_cp: .hword 0
  .asciz "CreateProcessW"
.p2align 1
hn_ct: .hword 0
  .asciz "CreateThread"
.p2align 1
hn_sl: .hword 0
  .asciz "Sleep"
.p2align 2
dllname: .asciz "COREDLL.dll"
.p2align 4
impdesc:
{old}
  .word SECRVA + (ilt_cp - start), 0, 0, SECRVA + (dllname - start), SECRVA + (iat_cp - start)
  .word 0, 0, 0, 0, 0
impend:
"""
    with tempfile.TemporaryDirectory() as t:
        s = os.path.join(t, 'stub.s'); ob = os.path.join(t, 'stub.o'); bn = os.path.join(t, 'stub.bin')
        open(s, 'w').write(asm)
        subprocess.check_call(['clang', '--target=armv7a-none-eabi', '-c', s, '-o', ob])
        subprocess.check_call(['llvm-objcopy', '-O', 'binary', '-j', '.text', ob, bn])
        syms = {}
        for ln in subprocess.check_output(['llvm-nm', ob], text=True).splitlines():
            p = ln.split()
            if len(p) == 3: syms[p[2]] = int(p[0], 16)
        blob = open(bn, 'rb').read()
    vsize = len(blob)
    raw = align(vsize, filal)
    vshift = align(vsize, secal)
    tail = [bytes(d[x[4]:x[4] + x[3]]) for x in secs[k:]]
    newhdrs = []
    for i, x in enumerate(secs):
        if i < k:
            newhdrs.append(x)
    newhdrs.append((b'.oihu', vsize, sec_rva, raw, sec_off, 0, 0, 0, 0, 0xE0000060))
    off = sec_off + raw
    struct.pack_into('<II', d, opt + 96 + 8 * 4, 0, 0)                           # signature
    ddirs = [struct.unpack_from('<II', d, opt + 96 + 8 * di)[0] for di in range(16)]
    for x, t in zip(secs[k:], tail):
        newhdrs.append((x[0], x[1], x[2] + vshift, x[3], off if x[3] else 0) + tuple(x[5:]))
        # data directories that point into a moved section move with it
        for di in range(16):
            r = ddirs[di]
            if di != 1 and x[2] <= r < x[2] + max(x[1], x[3]):
                struct.pack_into('<I', d, opt + 96 + 8 * di, r + vshift)
        off += x[3]
    for i, h in enumerate(newhdrs):
        struct.pack_into('<8sIIIIIIHHI', d, so + 40 * i, *h)
    end = max(h[2] + max(h[1], h[3]) for h in newhdrs)
    struct.pack_into('<H', d, pe + 6, nsec + 1)
    struct.pack_into('<I', d, opt + 56, align(end, secal))                       # SizeOfImage
    struct.pack_into('<I', d, opt + 16, sec_rva + syms['start'])                 # entry point
    struct.pack_into('<II', d, opt + 96 + 8, sec_rva + syms['impdesc'], syms['impend'] - syms['impdesc'])
    struct.pack_into('<I', d, opt + 64, 0)                                       # checksum (unused by CE)
    body = bytes(d[:sec_off]) + b'\0' * (sec_off - len(d[:sec_off]))
    d = bytearray(body + blob + b'\0' * (raw - vsize) + b''.join(tail))
    with open(o.dst, 'wb') as f: f.write(d)
    print('patched %s -> %s: entry %#x -> %#x, launches %s' % (o.src, o.dst, entry, sec_rva + syms['start'], o.launch))
    if thumb_entry:
        print('note: original entry is Thumb; the detour returns with bx (interworking).')

if __name__ == '__main__':
    main()
