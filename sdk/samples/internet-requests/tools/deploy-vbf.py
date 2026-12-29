#!/usr/bin/env python3
"""File-deployment VBFs.

The app reaches a head unit as a "deployment" VBF: a VBF whose
first block is a text descriptor listing files and where each one goes, and
whose other blocks are those files. The unit's own software download copies
them into place; nothing in the firmware is patched. The layout was worked out
by madboydwg (vbf-usb-pack, MIT) and checked against VBFs that a car has
installed: this tool rebuilds them byte for byte.

  deploy-vbf.py pack <pkg-folder> <out-folder> [--part 31667039] [--sw-version AA]
        makes one file, <NAME>_v<ver>.vbf, from an app folder (ManifestFile.ini at its top). It
        holds two modules, each with a destination of its own:
          the app    -> \\HDD3\\Qt\\0x<PackageID>\\app\\...
          its icons  -> \\SD\\Qt\\APPICON, \\SD\\Qt\\OTAICON
        The unit skips a part whose version it already has: new letters for every build.
  deploy-vbf.py info   <file.vbf>
  deploy-vbf.py unpack <file.vbf> <out-folder>

The part number, the version letters and the B= / V=
fields of the descriptor are the values a car has accepted; a unit on other
software may want other values (see --part, --desc-b, --desc-v)."""
import argparse
import binascii
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib

N, MAXLEN, MAXDIST = 1024, 17, 1000      # the LZSS of data_format_identifier 0x10


def lzss_decompress(d):
    win, r, out = bytearray(N), 1, bytearray()
    pos, nbits = 0, len(d) * 8

    def bits(p, n):
        i = p >> 3
        v = int.from_bytes(d[i:i + 3].ljust(3, b"\0"), "big")
        return (v >> (24 - (p & 7) - n)) & ((1 << n) - 1)
    while pos + 9 <= nbits:
        if bits(pos, 1):
            c = bits(pos + 1, 8); pos += 9
            out.append(c); win[r] = c; r = (r + 1) & (N - 1)
        else:
            if pos + 11 > nbits:
                break
            i = bits(pos + 1, 10)
            if i == 0:
                break
            if pos + 15 > nbits:
                raise ValueError("truncated LZSS stream")
            n = bits(pos + 11, 4) + 2; pos += 15
            for k in range(n):
                c = win[(i + k) & (N - 1)]
                out.append(c); win[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)


def lzss_compress(s):
    """greedy hash-chain encoder; any stream it writes decodes with the routine above"""
    head, prev = {}, [0] * N
    acc, nb, out = 0, 0, bytearray()
    n, p = len(s), 0
    while p < n:
        best_len, best_pos = 0, 0
        if p + 1 < n:
            c = head.get(s[p:p + 2], -1)
            maxl = min(MAXLEN, n - p)
            tries = 0
            while c >= 0 and p - c <= MAXDIST and tries < 64:
                if (c + 1) & (N - 1):                      # window index 0 is the end marker
                    ln = 0
                    while ln < maxl and s[c + ln] == s[p + ln]:
                        ln += 1
                    if ln > best_len:
                        best_len, best_pos = ln, c
                        if ln == maxl:
                            break
                nx = prev[c & (N - 1)]
                if nx >= c:
                    break
                c, tries = nx, tries + 1
        if best_len >= 2:
            acc = (acc << 15) | (((best_pos + 1) & (N - 1)) << 4) | (best_len - 2); nb += 15; adv = best_len
        else:
            acc = (acc << 9) | 0x100 | s[p]; nb += 9; adv = 1
        while nb >= 8:
            out.append((acc >> (nb - 8)) & 0xFF); nb -= 8
        acc &= (1 << nb) - 1
        for _ in range(adv):
            if p + 1 < n:
                key = s[p:p + 2]
                prev[p & (N - 1)] = head.get(key, -1)
                head[key] = p
            p += 1
    acc = (acc << 11); nb += 11                            # end marker: flag 0 + index 0
    while nb >= 8:
        out.append((acc >> (nb - 8)) & 0xFF); nb -= 8
    if nb:
        out.append((acc << (8 - nb)) & 0xFF)
    return bytes(out)


def header_text(part, sw_version, checksum, description="", comment=""):
    return ("vbf_version = 2.5;\r\nheader {\r\n" + comment + description +
            '    sw_part_number = "%s";\r\n    sw_version = "%s";\r\n    sw_part_type = EXE;\r\n'
            "    data_format_identifier = 0x10;\r\n    ecu_address = 0x1201;\r\n"
            "    file_checksum = 0x%08X;\r\n}" % (part, sw_version, checksum))


def frame(addr, packed, raw):
    """one block: address, stored length, stored bytes, then the CRC-16 of the unpacked data"""
    return struct.pack(">II", addr, len(packed)) + packed + struct.pack(">H", binascii.crc_hqx(raw, 0xFFFF))


def build(modules, part, sw_version, desc_b="CDDB_17_13_300", desc_v="050806110F00", comment="",
          compress=lzss_compress):
    """modules: [(base, [(path relative to base, bytes)])]; base: e.g. 'HDD3\\deploytemp\\'. Returns the VBF."""
    files = [f for _, fs in modules for f in fs]
    raw_total = sum(len(d) for _, d in files)
    packed = [compress(d) for _, d in files]

    def description(offsets):
        rows, at = ["SPA_PPLICATION  "], iter(offsets)
        for i, (base, fs) in enumerate(modules):
            data = b"".join(d for _, d in fs)
            rows.append(("M=%02d,Z=%08X,W=001,V=%s" % (len(modules), raw_total, desc_v) if i == 0 else "")
                        + ",S=46,N=%08X,B=%s,L=%08X,A=00000000,C=%08X,P=%s"
                        % (len(fs), desc_b, len(data), zlib.crc32(data) & 0xFFFFFFFF, base))
            rows += [",F=%s,a=%08X,l=%08X,i=00000000" % (name, next(at), len(d)) for name, d in fs]
        return "    description = {\r\n" + ",\r\n".join('        "%s"' % r for r in rows) + "\r\n    };\r\n"

    outer_len = len(header_text(part, sw_version, 0, comment=comment))
    inner = header_text(part, sw_version, 0, description([0] * len(files)), comment).encode("latin-1")
    # a file's offset: where its data starts when block 0 is counted at its unpacked size
    offsets, pos = [], outer_len + 10 + len(inner) + 8
    for c in packed:
        offsets.append(pos)
        pos += len(c) + 10
    inner = header_text(part, sw_version, 0, description(offsets), comment).encode("latin-1")
    body, packs = frame(0, compress(inner), inner), iter(packed)
    for _, fs in modules:
        addr = 0                                           # block address = unpacked offset within the module
        for _, data in fs:
            body += frame(addr, next(packs), data)
            addr += len(data)
    return header_text(part, sw_version, zlib.crc32(body) & 0xFFFFFFFF, comment=comment).encode("latin-1") + body


def parse(vbf):
    """-> (header text, [(address, unpacked data, stored length)], descriptor fields, modules, header length)
    a module is its own fields and "files": [(F, a, l)]"""
    i = vbf.index(b"header"); depth = 0
    for j in range(vbf.index(b"{", i), len(vbf)):
        ch = vbf[j:j + 1]
        if ch == b"{":
            depth += 1
        elif ch == b"}":
            depth -= 1
            if depth == 0:
                break
    hdr, o, blocks = vbf[:j + 1].decode("latin-1"), j + 1, []
    want = int(re.search(r"file_checksum\s*=\s*0x([0-9A-Fa-f]+)", hdr).group(1), 16)
    if want != zlib.crc32(vbf[j + 1:]) & 0xFFFFFFFF:
        raise ValueError("file_checksum does not match")
    fmt = int(re.search(r"data_format_identifier\s*=\s*0x([0-9A-Fa-f]+)", hdr).group(1), 16)
    while o + 10 <= len(vbf):
        addr, ln = struct.unpack_from(">II", vbf, o)
        comp = vbf[o + 8:o + 8 + ln]
        raw = lzss_decompress(comp) if fmt == 0x10 else comp
        if struct.unpack_from(">H", vbf, o + 8 + ln)[0] != binascii.crc_hqx(raw, 0xFFFF):
            raise ValueError("block at %x fails its CRC-16" % o)
        blocks.append((addr, raw, len(comp)))
        o += 10 + ln
    if o != len(vbf) or not blocks:
        raise ValueError("unexpected data after the last block")
    d0 = blocks[0][1].decode("latin-1")
    m = re.search(r"description\s*=\s*\{(.*?)\};", d0, re.S)
    if not m:
        raise ValueError("block 0 is not a deployment descriptor")
    text = "".join(re.findall(r'"([^"]*)"', m.group(1)))
    fields, modules = {}, []
    for key, value in re.findall(r"(?:^SPA_PPLICATION  |,)([A-Za-z])=([^,]*)", text):
        if key == "S":
            modules.append({"files": []})
        if key == "F":
            modules[-1]["files"].append([value])
        elif key in "al":
            modules[-1]["files"][-1].append(int(value, 16))
        elif key != "i":
            (modules[-1] if modules else fields)[key] = value
    return hdr, blocks, fields, modules, j + 1


def check(vbf):
    """re-reads a deployment VBF the way the unit would have to, and raises on any mismatch
    -> (header text, fields, modules, [the files' bytes, module by module])"""
    hdr, blocks, fields, modules, hdr_len = parse(vbf)
    payload = [b[1] for b in blocks[1:]]
    listed = sum(len(m["files"]) for m in modules)
    if listed != len(payload) or int(fields["M"]) != len(modules):
        raise ValueError("descriptor lists %d files in %d modules, the VBF holds %d" % (listed, len(modules), len(payload)))
    pos, rest = hdr_len + 10 + len(blocks[0][1]) + 8, iter(blocks[1:])
    for m in modules:
        addr, data = 0, b""
        if int(m["N"], 16) != len(m["files"]):
            raise ValueError("a module's file count is wrong")
        for (name, a, ln), (baddr, raw, clen) in zip(m["files"], rest_of(rest, len(m["files"]))):
            if a != pos or ln != len(raw) or baddr != addr:
                raise ValueError("%s: offset, length or block address is wrong" % name)
            pos += clen + 10
            addr += ln
            data += raw
        if int(m["L"], 16) != len(data):
            raise ValueError("a module's size is wrong")
        if int(m["C"], 16) != zlib.crc32(data) & 0xFFFFFFFF:
            raise ValueError("a module's CRC-32 is wrong")
    if int(fields["Z"], 16) != sum(len(p) for p in payload):
        raise ValueError("total size field is wrong")
    return hdr, fields, modules, payload


def rest_of(it, n):
    return [next(it) for _ in range(n)]


def read_manifest(pkg):
    b = open(os.path.join(pkg, "ManifestFile.ini"), "rb").read()
    t = b.decode("utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("latin-1")

    def get(key):
        m = re.search(r'^[ \t]*%s[ \t]*=[ \t]*"?([^"\r\n;]*)"?' % key, t, re.M)
        return m.group(1).strip() if m else ""
    return int(get("PackageID"), 16), get("ApplicationName"), get("IconPath"), get("IconPathOTA")


def native(exe):
    """the encoder of tools/lzss.c, as a function"""
    def run(data):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            open(a, "wb").write(data)
            subprocess.check_call([exe, a, b])
            return open(b, "rb").read()
    return run


def cmd_pack(o):
    pid, name, icon, icon_ota = read_manifest(o.pkg)
    tag = re.sub(r"[^A-Za-z0-9]", "", name)[:8] or "App"
    keep = ("Keeps \\HDD3\\Qt\\0x%08X\\data in place." % pid).encode()
    app = []
    for root, dirs, fs in os.walk(o.pkg):
        dirs.sort()
        for f in sorted(fs):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, o.pkg).replace("/", "\\")
            app.append(("..\\Qt\\0x%08X\\app\\%s" % (pid, rel), open(p, "rb").read()))
    app.append(("..\\Qt\\0x%08X\\data\\placeholder.txt" % pid, keep))
    icons = []
    for kind, f in (("APPICON", icon), ("OTAICON", icon_ota)):
        if not f or not os.path.isfile(os.path.join(o.pkg, f)):
            sys.exit("the manifest's icon %r is not in the package" % f)
        icons.append(("..\\Qt\\%s\\0x%08X001.png" % (kind, pid), open(os.path.join(o.pkg, f), "rb").read()))
    modules = [("HDD3\\deploytemp\\", app), ("SD\\deploytemp\\", icons)]
    fname = "%s_v%s.vbf" % (tag, o.app_version)
    vbf = build(modules, o.part, o.sw_version, desc_b=o.desc_b, desc_v=o.desc_v, compress=native(o.lzss) if o.lzss else lzss_compress)
    _, _, got, payload = check(vbf)                        # read it back before it is written
    if ([(m["P"], [f[0] for f in m["files"]]) for m in got] != [(base, [f[0] for f in fs]) for base, fs in modules]
            or payload != [d for _, fs in modules for _, d in fs]):
        sys.exit("self-check failed for " + fname)
    os.makedirs(o.out, exist_ok=True)
    open(os.path.join(o.out, fname), "wb").write(vbf)
    print("wrote %s: part %s%s, %d files, %d bytes" % (fname, o.part, o.sw_version, len(payload), len(vbf)))


def cmd_info(o):
    hdr, fields, modules, payload = check(open(o.vbf, "rb").read())
    for k in ("sw_part_number", "sw_version", "sw_part_type", "data_format_identifier", "ecu_address"):
        m = re.search(k + r"\s*=\s*([^;]+);", hdr)
        print("%-24s %s" % (k, m.group(1).strip() if m else "-"))
    print("descriptor               " + " ".join("%s=%s" % kv for kv in sorted(fields.items())))
    for m in modules:
        print("module                   " + " ".join("%s=%s" % kv for kv in sorted(m.items()) if kv[0] != "files"))
        for name, _, ln in m["files"]:
            print("  %8d  %s" % (ln, name))
    print("checksums, offsets and sizes all agree")
    return modules, payload


def cmd_unpack(o):
    modules, payload = cmd_info(o)
    names = [m["P"] + f[0] for m in modules for f in m["files"]]
    base = os.path.realpath(o.out)
    for name, data in zip(names, payload):
        # P is e.g. HDD3\deploytemp\ and F is relative to it: show the tree as it lands on the unit
        parts = [p for p in name.split("\\") if p]
        stack = []
        for p in parts:
            if p == "..":
                stack.pop()
            else:
                stack.append(p)
        dst = os.path.realpath(os.path.join(base, *stack))
        if not dst.startswith(base + os.sep):
            sys.exit("unsafe path in descriptor: " + name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(data)
    print("unpacked to", base)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack"); p.add_argument("pkg"); p.add_argument("out")
    p.add_argument("--part", default="31667039", help="8-digit part number the files ride on")
    p.add_argument("--sw-version", default="AA", help="two letters, others than those installed last")
    p.add_argument("--app-version", default="0.1.0", help="only used in the file names")
    p.add_argument("--lzss", help="a program that compresses (tools/lzss.c), instead of the slow encoder here")
    p.add_argument("--desc-b", default="CDDB_17_13_300"); p.add_argument("--desc-v", default="050806110F00")
    p = sub.add_parser("info"); p.add_argument("vbf")
    p = sub.add_parser("unpack"); p.add_argument("vbf"); p.add_argument("out")
    o = ap.parse_args()
    if o.cmd == "pack":
        if not re.match(r"^\d{8}$", o.part) or not re.match(r"^[A-Z]{2}$", o.sw_version):
            sys.exit("--part is 8 digits, --sw-version two capital letters")
        cmd_pack(o)
    elif o.cmd == "info":
        cmd_info(o)
    else:
        cmd_unpack(o)


if __name__ == "__main__":
    main()
