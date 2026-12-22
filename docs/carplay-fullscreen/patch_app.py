#!/usr/bin/env python3
"""patch_app.py - full-screen native CarPlay (748x840), app part EXE_32141790 of the old v3.0 Volvo SPA IHU.

usage:  python patch_app.py <your stock EXE_32141790.vbf> <output .vbf>

Pure Python 3.8+, no packages. Needs ihulib.py next to it. Takes about 5 minutes and ~2.5 GB of RAM
(the app part decodes to a 400 MB FAT32 volume). It reads YOUR file, finds DiPO.exe and DipoClient.dll on
the volume, finds every edit by a byte pattern inside that file, refuses to go on if a pattern is not
found exactly once or the bytes there are not the expected stock bytes, prints every change, and writes a
new VBF: LZSS stream re-encoded only around the edits, block CRC16 and file_checksum recomputed, and the
whole block decoded again and compared before it is written. The input file is never modified.

What it changes, and why: see PATCHES.md. CarPlay edits only (DiPO.exe, DipoClient.dll); the Android
Auto files are not touched. Flash it together with an OS part patched by patch_os.py.
"""
import hashlib, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ihulib as L

# (id, file on the volume, search pattern (hex, ?? = any byte), offset of the edit from the pattern start,
#  stock bytes, new bytes, what it does)
PATCHES = [
    ('DIPO-1', 'DiPO.exe', '1e3ea0e300308de5bb3fa0e36a2fa0e30a10a0e3', 0, '1e3ea0e300308de5bb3fa0e36a2fa0e30a10a0e3', '483300e300308de5ec3200e3482000e30a1000e3',
     'start-up video area (10,424,748,480) -> (10,72,748,840)'),
    ('DIPO-2', 'DiPO.exe', '4c2083e2bb3fa0e3', 4, 'bb3fa0e3', 'ec3200e3',
     'screen widthPixels sent to the iPhone 748 (same value, re-encoded)'),
    ('DIPO-3', 'DiPO.exe', '502083e21e3ea0e3', 4, '1e3ea0e3', '483300e3',
     'screen heightPixels sent to the iPhone 480 -> 840'),
    ('DIPO-4', 'DiPO.exe', '602083e23c30a0e3', 4, '3c30a0e3', '1e30a0e3',
     'screen maxFPS 60 -> 30'),
    ('DIPO-5', 'DiPO.exe', '542083e28630a0e3', 4, '8630a0e3', '863000e3',
     'screen widthPhysical 134 mm (same value, re-encoded)'),
    ('DIPO-6', 'DiPO.exe', '582083e25630a0e3', 4, '5630a0e3', '963000e3',
     'screen heightPhysical 86 -> 150 mm (square pixels)'),
    ('DIPO-7', 'DiPO.exe', 'f02083e20a30a0e3', 4, '0a30a0e3', '0a3000e3',
     'touch area x 10 (same value, re-encoded)'),
    ('DIPO-8', 'DiPO.exe', 'f42083e2ce3100e3', 4, 'ce3100e3', '483000e3',
     'touch area y 462 -> 72'),
    ('DIPO-9', 'DiPO.exe', 'f82083e2bb3fa0e3', 4, 'bb3fa0e3', 'ec3200e3',
     'touch area w 748 (same value, re-encoded)'),
    ('DIPO-10', 'DiPO.exe', 'fc2083e21e3ea0e3', 4, '1e3ea0e3', '483300e3',
     'touch area h 480 -> 840'),
    ('DIPO-11', 'DiPO.exe', '40309de5f03083e210209de5003093e5033042e010308de540309de5f43083e214209de5003093e5033042e0', 0, '40309de5f03083e210209de5003093e5033042e010308de540309de5f43083e214209de5003093e5033042e0', '10209de50a3042e2012ca0e3920303e02334a0e110308de514209de5483042e2012ca0e3920303e02334a0e1',
     'touch x,y relative to the panel at (10,72), scale 256/256'),
    ('DIPO-12', 'DiPO.exe', '68309de50c2083e238309de5003082e5', 8, '38309de5', '0a3000e3',
     'video area event: x forced to 10'),
    ('DIPO-13', 'DiPO.exe', '102083e234309de5', 4, '34309de5', '483000e3',
     'video area event: y forced to 72'),
    ('DIPO-14', 'DiPO.exe', '142083e230309de5', 4, '30309de5', 'ec3200e3',
     'video area event: w forced to 748'),
    ('DIPO-15', 'DiPO.exe', '182083e22c309de5', 4, '2c309de5', '483300e3',
     'video area event: h forced to 840'),
    ('CLI-1', 'DipoClient.dll', '0738a0e3040056e3028b83e3', 0, '0738a0e3040056e3028b83e3', '0236a0e3040056e3008083e3',
     'CarPlay frame buffer 0x70800 -> 2 MiB'),
    ('CLI-2', 'DipoClient.dll', '0738a0e3026b83e3', 0, '0738a0e3026b83e3', '0236a0e3006083e3',
     'CarPlay frame buffer (second site) 0x70800 -> 2 MiB'),
    ('CLI-3', 'DipoClient.dll', 'b482051018080700', 4, '18080700', '18002000',
     'CarPlay frame buffer literal 0x70818 -> 0x200018'),
]


def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    src, dst = sys.argv[1:3]
    if os.path.exists(dst): sys.exit(f'{dst} already exists: output must be a new file')
    t0 = time.time()
    raw = open(src, 'rb').read()
    print(f'input  {src}\n       {len(raw)} bytes  sha256 {hashlib.sha256(raw).hexdigest().upper()}')
    hdr, blocks = L.vbf_parse(raw)
    del raw
    if L.vbf_header_field(hdr, 'sw_part_number') != '32141790':
        sys.exit('not the app part (sw_part_number 32141790)')
    if L.vbf_header_field(hdr, 'data_format_identifier').lower() != '0x10':
        sys.exit('unexpected data_format_identifier (want 0x10, LZSS)')
    comp = blocks[1][1]
    print('decoding block 1 (LZSS, ~400 MB) ...', flush=True)
    vol, _, _ = L.lzss_decode(comp)
    if L.crc16(vol) != blocks[1][2]: sys.exit('block 1 CRC16 mismatch: damaged input')
    vol = bytes(vol)
    fs = L.Fat32(vol)
    new = bytearray(vol)
    regions = {}
    print('patching:')
    for pid, name, pat, at, old, newb, why in PATCHES:
        if name not in regions:
            path, size, cl = fs.find(name)
            regions[name] = L.Region(vol, fs.extents(cl, size), path)
        L.apply(new, regions[name], pid, pat, old, newb, why, at)
    print('re-encoding block 1 (LZSS) around the changes ...', flush=True)
    blocks[1][1] = L.lzss_splice(comp, vol, new)
    blocks[1][2] = L.crc16(new)
    del vol, new
    out = L.vbf_build(hdr, blocks)
    L.vbf_parse(out)                               # file_checksum self-check
    with open(dst, 'wb') as f: f.write(out)
    print(f'output {dst}\n       {len(out)} bytes  sha256 {hashlib.sha256(out).hexdigest().upper()}')
    print(f'{len(PATCHES)} edits, done in {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
