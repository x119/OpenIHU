#!/usr/bin/env python3
"""OpenIHU SDK - post-link fixups so the WinCE7 loader accepts an lld-link PE:
machine THUMB, CE subsystem + version 7.0, no DYNAMIC_BASE/NX, and aligned
import/export directories (the CE loader faults on misaligned ones)."""
import sys,struct
p=sys.argv[1]; d=bytearray(open(p,'rb').read())
pe=struct.unpack_from('<I',d,0x3c)[0]
assert d[pe:pe+4]==b'PE\0\0'
struct.pack_into('<H',d,pe+4,0x1c2)            # Machine THUMB
opt=pe+24
struct.pack_into('<HH',d,opt+40,7,0)           # OS version
struct.pack_into('<HH',d,opt+48,7,0)           # subsystem version
struct.pack_into('<H',d,opt+68,9)              # WINDOWS_CE_GUI
struct.pack_into('<H',d,opt+70,struct.unpack_from('<H',d,opt+70)[0]&~0x4140) # clear DYNAMIC_BASE/NX/HIGH_ENTROPY-ish bits
open(p,'wb').write(d); print('fixed',p)
# CE loader faults on misaligned export/import directories: move them to aligned spots at the end of their section
d=bytearray(open(p,'rb').read())
nsec=struct.unpack_from('<H',d,pe+6)[0]; so=opt+struct.unpack_from('<H',d,pe+20)[0]
for di,nm in ((0,'export'),(1,'import')):
    drva,dsz=struct.unpack_from('<II',d,opt+96+8*di)
    if not drva or drva%4==0: continue
    for i in range(nsec):
        sh=so+40*i; vs,va,rs,ro=struct.unpack_from('<IIII',d,sh+8)
        if va<=drva<va+vs:
            new=(va+vs+3)&~3
            assert new+dsz<=va+rs, 'no slack for '+nm
            d[ro+new-va:ro+new-va+dsz]=d[ro+drva-va:ro+drva-va+dsz]
            struct.pack_into('<I',d,opt+96+8*di,new); struct.pack_into('<I',d,sh+8,new+dsz-va)
            print('moved %s dir %x -> %x'%(nm,drva,new)); break
open(p,'wb').write(d)
# export directory internal arrays must be aligned too (functions/names 4, ordinals 2)
d=bytearray(open(p,'rb').read())
erva=struct.unpack_from('<I',d,opt+96)[0]
def sec_of(r):
    for i in range(nsec):
        sh=so+40*i; vs,va,rs,ro=struct.unpack_from('<IIII',d,sh+8)
        if va<=r<va+max(vs,rs): return sh,vs,va,rs,ro
if erva:
    sh,vs,va,rs,ro=sec_of(erva); eo=ro+erva-va
    nf,nn=struct.unpack_from('<II',d,eo+20)
    for fld,cnt,al in ((28,4*nf,4),(32,4*nn,4),(36,2*nn,4)):
        r=struct.unpack_from('<I',d,eo+fld)[0]
        if r%al==0: continue
        vs=struct.unpack_from('<I',d,sh+8)[0]
        new=(va+vs+3)&~3; assert new+cnt<=va+rs,'no slack for export arrays'
        d[ro+new-va:ro+new-va+cnt]=d[ro+r-va:ro+r-va+cnt]
        struct.pack_into('<I',d,eo+fld,new); struct.pack_into('<I',d,sh+8,new+cnt-va)
        print('moved export array +%d %x -> %x'%(fld,r,new))
    open(p,'wb').write(d)
# The CE7 kernel starts the main thread in ARM state, so the entry must be the
# ARM stub in crt/entry.s. lld marks every code symbol as Thumb (odd address):
# clear that bit when the entry is our ARM stub (first word = push {r4,lr}).
d=bytearray(open(p,'rb').read())
ep=struct.unpack_from('<I',d,opt+16)[0]
if ep&1:
    for i in range(nsec):
        sh=so+40*i; vs,va,rs,ro=struct.unpack_from('<IIII',d,sh+8)
        if va<=ep<va+vs:
            w=struct.unpack_from('<I',d,ro+(ep&~1)-va)[0]
            if w==0xE92D4010:
                struct.pack_into('<I',d,opt+16,ep&~1); print('ARM entry %x -> %x'%(ep,ep&~1))
            else:
                print('WARNING: Thumb entry point %x (link with crt/entry.s)'%ep)
            break
    open(p,'wb').write(d)
