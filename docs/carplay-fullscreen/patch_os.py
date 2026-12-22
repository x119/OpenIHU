#!/usr/bin/env python3
"""patch_os.py - full-screen native CarPlay (748x840), OS part EXE_32141792 of the old v3.0 Volvo SPA IHU.

usage:  python patch_os.py <your stock EXE_32141792.vbf> <output .vbf>

Pure Python 3.8+, no packages. Needs ihulib.py next to it. Takes about 10 minutes and ~1.5 GB of RAM.
It reads YOUR file, finds every edit by a byte pattern, refuses to go on if a pattern is not found exactly
once or the bytes there are not the expected stock bytes, prints every change, and writes a new VBF:
LZSS stream re-encoded only around the edits, block CRC16 and file_checksum recomputed, and the whole
result decoded again and compared before it is written. The input file is never modified.

What it changes, and why: see PATCHES.md (ids below match the table there). CarPlay edits only: the
Android Auto parts of the B17 build are left out, so stock Android Auto code is untouched.
Flash it together with an app part patched by patch_app.py: app and OS must agree on 748x840.
"""
import hashlib, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ihulib as L

# (id, ROM module or file, search pattern (hex, ?? = any byte), offset of the edit from the pattern start,
#  stock bytes, new bytes, what it does)
PATCHES = [
    ('DSF-1', 'DipoSourceFilter.dll', '4139a0e3be4d83e3', 0, '4139a0e3be4d83e3', '7339a0e3324e83e3',
     'media type biSizeImage 748*480*3 -> 748*840*3'),
    ('DSF-2', 'DipoSourceFilter.dll', 'bb9fa0e31eaea0e3', 4, '1eaea0e3', 'd2afa0e3',
     'media type biHeight 480 -> 840 (biWidth is already 748)'),
    ('DSF-3', 'DipoSourceFilter.dll', '4139a0e3be3d83e3', 0, '4139a0e3be3d83e3', '7339a0e3323e83e3',
     'DecideBufferSize cbBuffer 748*480*3 -> 748*840*3'),
    ('DSF-4', 'DipoSourceFilter.dll', '0738a0e302eb83e3', 0, '0738a0e302eb83e3', '0236a0e300e083e3',
     'largest CarPlay sample accepted 0x70800 -> 2 MiB'),
    ('DSF-5', 'DipoSourceFilter.dll', 'd0746e4118080700', 4, '18080700', '18002000',
     'sample buffer size literal 0x70818 -> 0x200018 (2 MiB + 24)'),
    ('DEC-1', 'DecoderFilterH264.dll', '1c308de50030a0e3', 4, '0030a0e3', 'bb0f57e3',
     'decoder init: cmp r7,#748 (r7 = stream width) over a redundant mov r3,#0'),
    ('DEC-2', 'DecoderFilterH264.dll', '0c108de234308de5', 4, '34308de5', '0f7da003',
     'decoder init: moveq r7,#960 over a redundant store: 748-wide stream announced as 960 wide (sls13n)'),
    ('REN-1', 'DTDVideoRenderer.dll', '0737a0e302ea83e3', 0, '0737a0e302ea83e3', '0336a0e300e083e3',
     'renderer frame size cap 1,843,200 -> 3 MiB'),
    ('VPU-1', 'HMIManager.exe', '9e1100e31e3ea0e3', 0, '9e1100e31e3ea0e3', '481000e3483300e3',
     'CarPlay video layout (10,y,748,h): y 414 -> 72, h 480 -> 840'),
    ('VPU-2', 'HMIManager.exe', '1e3ea0e3bb2fa0e39e1100e3', 0, '1e3ea0e3bb2fa0e39e1100e3', '483300e3bb2fa0e3481000e3',
     'CarPlay video layout, second call site: h 480 -> 840, y 414 -> 72'),
    ('HIDE-1', 'HMIManager.exe', '5c339fe5a4139fe52c004be2003093e533ff2fe10010a0e1150b0ee3090040e30220a0e3a4133aeb', 0, '5c339fe5a4139fe52c004be2003093e533ff2fe10010a0e1150b0ee3090040e30220a0e3a4133aeb', '8c339fe5b4039fe50910a0e1003093e533ff2fe1ac339fe50010a0e3003093e533ff2fe10000a0e1',
     'full screen: debug-log call -> setVisible(source icon, false)'),
    ('HIDE-2', 'HMIManager.exe', '2c339fe51e20a0e3', 4, '1e20a0e3', '7d2ea0e3',
     'full screen: CarPlay title y 30 -> 2000 (off screen)'),
    ('HIDE-3', 'HMIManager.exe', '14339fe5f4029fe5', 4, 'f4029fe5', '34039fe5',
     'full screen: object for the next call = header plate'),
    ('HIDE-4', 'HMIManager.exe', 'fc329fe52c20a0e38e1fa0e3003093e533ff2fe1', 0, 'fc329fe52c20a0e38e1fa0e3003093e533ff2fe1', '34339fe50010a0e3003093e533ff2fe10000a0e1',
     'full screen: setPos(568,44) -> setVisible(header plate, false)'),
    ('HIDE-5', 'HMIManager.exe', '84329fe5c4129fe52c004be2003093e533ff2fe10010a0e1150b0ee3090040e30220a0e36e133aeb', 0, '84329fe5c4129fe52c004be2003093e533ff2fe10010a0e1150b0ee3090040e30220a0e36e133aeb', 'b4329fe5d4029fe50910a0e1003093e533ff2fe1d4329fe50110a0e3003093e533ff2fe10000a0e1',
     'normal view: debug-log call -> setVisible(header plate, true)'),
    ('TILE-1', 'HMIManager.exe', '5c289fe5153ea0e3', 4, '153ea0e3', '093da0e3',
     'home, normal state: 4th tile iMoveOther 336 -> 576 (base y moved 240 -> 0)'),
    ('TILE-2', 'HMIManager.exe', '40139fe5153ea0e3', 4, '153ea0e3', '093da0e3',
     'home, normal state: 4th tile iMoveOther 336 -> 576'),
    ('TILE-3', 'HMIManager.exe', '702b9fe5153ea0e3', 4, '153ea0e3', '093da0e3',
     'home, normal state: 4th tile iMoveOther 336 -> 576'),
    ('TILE-4', 'HMIManager.exe', '10229fe5153ea0e3', 4, '153ea0e3', '093da0e3',
     'home, normal state: 4th tile iMoveOther 336 -> 576'),
    ('TILE-5', 'HMIManager.exe', '58149fe5003093e50320a0e3', -144, '253ea0e3', '0d3da0e3',
     'home, Navi/Media/Phone maximised: 4th tile iMoveOther 592 -> 832'),
    ('TILE-6', 'HMIManager.exe', '58149fe5003093e50120a0e3', -144, '253ea0e3', '0d3da0e3',
     'home, Navi/Media/Phone maximised: 4th tile iMoveOther 592 -> 832'),
    ('TILE-7', 'HMIManager.exe', 'd8249fe5253ea0e3', 4, '253ea0e3', '0d3da0e3',
     'home, Navi/Media/Phone maximised: 4th tile iMoveOther 592 -> 832'),
    ('TILE-8', 'HMIManager.exe', 'd0269fe5023ca0e3', 4, '023ca0e3', 'be3fa0e3',
     'home, 4th tile maximised: iResizeOther 512 -> 760 (tile 840 high)'),
    ('TILE-9', 'HMIManager.exe', '40269fe50030a0e350104be2', 4, '0030a0e3', '843300e3',
     'home, 4th tile maximised: iMoveMedia 0 -> 900 (off screen)'),
    ('TILE-10', 'HMIManager.exe', 'cc259fe50030a0e350104be2', 4, '0030a0e3', '843300e3',
     'home, 4th tile maximised: iMoveNavi 0 -> 900 (off screen)'),
    ('TILE-11', 'HMIManager.exe', '58259fe50030a0e350104be2', 4, '0030a0e3', '843300e3',
     'home, 4th tile maximised: iMovePhone 0 -> 900 (off screen)'),
    ('STR-1', 'HMIManager.exe', '27007d007d0000000000408b', -90, '3700340038007800340038003000', '3700340038007800380034003000',
     'plug bounds of ScrCarPlayVideoArea "748x480" -> "748x840"'),
    ('STR-2', 'HMIManager.exe', '61006e0065006c005f004300', -50, '3700340038007800340038003000', '3700340038007800380034003000',
     'plug bounds of CarPlayVideoPanel "748x480" -> "748x840"'),
    ('STR-3', 'HMIManager.exe', '720050006c00610079002700', -62, '3700360038007800350039003200', '3700360038007800380034003000',
     'plug bounds of ScrCarPlay "768x592" -> "768x840"'),
    ('LAY-1', 'layoutCreators.dat', '3e630000f0000000', 4, 'f0000000', '00000000',
     'ScrHomeScreen: 4th tile placement y 240 -> 0'),
    ('LAY-2', 'layoutCreators.dat', '00000000000200003e630000', 4, '00020000', 'f8020000',
     'ScrHomeScreen: 4th tile resize range 512 -> 760'),
    ('LAY-3', 'layoutCreators.dat', '0000800000020000', 4, '00020000', 'f8020000',
     'ScrHomeScreen: 4th tile resize range (2) 512 -> 760'),
    ('LAY-4', 'layoutCreators.dat', '00004d0000000000500200007e630000', 8, '50020000', 'e8030000',
     'ScrHomeScreen: Navi tile move range 592 -> 1000'),
    ('LAY-5', 'layoutCreators.dat', '0663000050020000', 4, '50020000', 'e8030000',
     'ScrHomeScreen: Navi tile move range (2) 592 -> 1000'),
    ('LAY-6', 'layoutCreators.dat', '00004d00000000005002000069630000', 8, '50020000', 'e8030000',
     'ScrHomeScreen: Media tile move range 592 -> 1000'),
    ('LAY-7', 'layoutCreators.dat', '0963000050020000', 4, '50020000', 'e8030000',
     'ScrHomeScreen: Media tile move range (2) 592 -> 1000'),
    ('LAY-8', 'layoutCreators.dat', '00004d0000000000500200003e630000', 8, '50020000', 'e8030000',
     'ScrHomeScreen: 4th tile move range 592 -> 1000'),
    ('LAY-9', 'layoutCreators.dat', '0c63000050020000', 4, '50020000', 'e8030000',
     'ScrHomeScreen: 4th tile move range (2) 592 -> 1000'),
    ('LAY-10', 'layoutCreators.dat', '00000080f0000000', 4, 'f0000000', '00000000',
     'ScrHomeScreen: 4th tile move record base y 240 -> 0'),
    ('LAY-11', 'layoutCreators.dat', '00004d00000000005002000054630000', 8, '50020000', 'e8030000',
     'ScrHomeScreen: Phone tile move range 592 -> 1000'),
    ('LAY-12', 'layoutCreators.dat', '0f63000050020000', 4, '50020000', 'e8030000',
     'ScrHomeScreen: Phone tile move range (2) 592 -> 1000'),
    ('LAY-13', 'layoutCreators.dat', '000000005002000302006600', 4, '50020003', '48030003',
     'ScrOtherAppWidget: app slot 768x592 -> 768x840'),
    ('LAY-14', 'layoutCreators.dat', '650d00000064640050020003000000ff01050204', 8, '50020003', '48030003',
     'ScrCarPlay: screen 768x592 -> 768x840'),
    ('LAY-15', 'layoutCreators.dat', '3b6c000066000a00e001ec02', 4, '66000a00e001ec02', '00000a004803ec02',
     'ScrCarPlay: UscDipoPanel at (x10,y102) 748x480 -> (x10,y0) 748x840'),
    ('LAY-16', 'layoutCreators.dat', '000008006600fa02', 4, '6600fa02', '0000fa02',
     'ScrCarPlay: header touch strip height 102 -> 0'),
    ('LAY-17', 'layoutCreators.dat', '00640064e001ec02', 4, 'e001ec02', '4803ec02',
     'CarPlayVideoPanel 748x480 -> 748x840'),
    ('LAY-18', 'layoutCreators.dat', '00000000e001ec0202006500', 4, 'e001ec02', '4803ec02',
     'CarPlayVideoPanel: ScalablePanel 748x480 -> 748x840'),
    ('LAY-19', 'layoutCreators.dat', '436c000000000000e001ec0200297100', 8, 'e001ec02', '4803ec02',
     'CarPlayVideoPanel: DipoTouchPanel 748x480 -> 748x840'),
    ('LAY-20', 'layoutCreators.dat', '476c000000000000e001ec0200009600', 8, 'e001ec02', '4803ec02',
     'CarPlayVideoPanel: videoArea 748x480 -> 748x840'),
    ('LAY-21', 'layoutCreators.dat', 'ffffffffe001ec02', 4, 'e001ec02', '4803ec02',
     'ScrCarPlayVideoArea 748x480 -> 748x840'),
    ('LAY-22', 'layoutCreators.dat', '00000000e001ec0202006a00', 4, 'e001ec02', '4803ec02',
     'ScrCarPlayVideoArea: PicVideoArea 748x480 -> 748x840'),
]
FILES = {'layoutCreators.dat'}          # ROM files; everything else is a ROM module (exe/dll)


def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    src, dst = sys.argv[1:3]
    if os.path.exists(dst): sys.exit(f'{dst} already exists: output must be a new file')
    t0 = time.time()
    raw = open(src, 'rb').read()
    print(f'input  {src}\n       {len(raw)} bytes  sha256 {hashlib.sha256(raw).hexdigest().upper()}')
    hdr, blocks = L.vbf_parse(raw)
    if L.vbf_header_field(hdr, 'sw_part_number') != '32141792':
        sys.exit('not the OS part (sw_part_number 32141792)')
    if L.vbf_header_field(hdr, 'data_format_identifier').lower() != '0x10':
        sys.exit('unexpected data_format_identifier (want 0x10, LZSS)')
    comp = blocks[1][1]
    print('decoding block 1 (LZSS) ...', flush=True)
    blk, _, _ = L.lzss_decode(comp)
    if L.crc16(blk) != blocks[1][2]: sys.exit('block 1 CRC16 mismatch: damaged input')
    fr, nk = L.frames_parse(blk)
    print(f'  {len(fr)} LZ4 frames, ROM image {len(nk):#x} bytes')
    rom = L.CeRom(nk)
    new = bytearray(nk)
    regions = {}
    print('patching:')
    for pid, name, pat, at, old, newb, why in PATCHES:
        if name not in regions:
            regions[name] = L.Region(nk, rom.file(name) if name in FILES else rom.module(name), name)
        L.apply(new, regions[name], pid, pat, old, newb, why, at)
    new = bytes(new)
    print('re-packing the changed LZ4 frames:')
    blk2 = L.frames_splice(blk, fr, nk, new)
    fr2, chk = L.frames_parse(blk2)
    if chk != new: sys.exit('internal error: frames do not decode to the patched image')
    print('re-encoding block 1 (LZSS) around the changes ...', flush=True)
    blocks[1][1] = L.lzss_splice(comp, blk, blk2)
    blocks[1][2] = L.crc16(blk2)
    out = L.vbf_build(hdr, blocks)
    L.vbf_parse(out)                               # file_checksum self-check
    with open(dst, 'wb') as f: f.write(out)
    print(f'output {dst}\n       {len(out)} bytes  sha256 {hashlib.sha256(out).hexdigest().upper()}')
    print(f'{len(PATCHES)} edits, done in {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
