"""ihulib: containers of the old (v3.0) Volvo SPA IHU software parts, pure Python 3, no dependencies.

  VBF       text header + blocks {addr u32 BE, length u32 BE, data, CRC16 u16 BE}; file_checksum = CRC32
            of everything after the header. With data_format_identifier = 0x10 each block's data is LZSS.
  LZSS      Volvo "0x10" LZSS: MSB-first bit stream; flag 1 + 8-bit literal, or flag 0 + 10-bit ring
            position + 1 (0 = end of stream) + 4-bit length - 2. 1024-byte ring, zero filled, written at
            (output position mod 1024). The block CRC16 (CCITT, init 0xFFFF) is over the DECODED data.
  OS frames The OS part's block 1 decodes to 4 MiB slots: {sum32 u32, decoded size u32, frame size u32}
            + a raw LZ4 block; the decoded frames joined are the Windows CE ROM image (nk).
            sum32 = 32-bit sum of the slot's little-endian words after the first one.
  FAT32     The app part's block 1 decodes to a FAT32 volume.

Nothing in here is Volvo data. Edits are spliced: only the compressed bits around a change are re-encoded,
everything else is kept bit for bit, so a patched part decodes to the stock data except at your edits.
"""
import binascii, bisect, struct

# ------------------------------------------------------------------------------------------------ VBF
def crc16(b):
    return binascii.crc_hqx(b, 0xFFFF)


def vbf_parse(d):
    """-> (header bytes, [[addr, data, crc16], ...])"""
    i = d.find(b'header'); i = d.find(b'{', i); depth = 0
    while True:
        c = d[i:i + 1]
        if c == b'{': depth += 1
        elif c == b'}':
            depth -= 1
            if depth == 0: break
        elif not c: raise ValueError('VBF header not closed')
        i += 1
    h = i + 1; pos = h; blocks = []
    while pos + 8 <= len(d):
        a, n = struct.unpack_from('>II', d, pos)
        blocks.append([a, d[pos + 8:pos + 8 + n], struct.unpack_from('>H', d, pos + 8 + n)[0]])
        pos += 10 + n
    if pos != len(d): raise ValueError('VBF blocks do not end at the end of the file')
    hdr = d[:h]
    if binascii.crc32(d[h:]) != vbf_file_checksum(hdr):
        raise ValueError('VBF file_checksum does not match: not a valid VBF')
    return hdr, blocks


def vbf_file_checksum(hdr):
    s = hdr[hdr.find(b'file_checksum'):]
    return int(s[s.find(b'=') + 1:s.find(b';')].strip(), 16)


def vbf_header_field(hdr, name):
    s = hdr[hdr.find(name.encode()):]
    return s[s.find(b'=') + 1:s.find(b';')].strip().strip(b'"').decode()


def vbf_build(hdr, blocks):
    body = bytearray()
    for a, data, c in blocks:
        body += struct.pack('>II', a, len(data)) + data + struct.pack('>H', c)
    s = hdr[hdr.find(b'file_checksum'):]; old = s[:s.find(b';') + 1]
    new = b'file_checksum = 0x%08X;' % binascii.crc32(bytes(body))
    if hdr.count(old) != 1 or len(old) != len(new): raise ValueError('unexpected file_checksum line')
    return hdr.replace(old, new) + bytes(body)


# ------------------------------------------------------------------------------------------------ LZSS
def lzss_decode(src, marks=()):
    """Decode. marks: sorted output positions. Returns (out, eof_state, {mark: (floor, ceil)}) where floor is
    the last token boundary (bit position, output position) at or before the mark and ceil the first at or
    after it (None past the end)."""
    out = bytearray(); app = out.append
    n = len(src); acc = 0; nb = 0; ip = 0; bit = 0
    marks = list(marks); mi = 0; nm = marks[0] if marks else 1 << 62
    pb, po = 0, 0; res = {}
    while True:
        o = len(out)
        if o >= nm:
            while mi < len(marks) and marks[mi] <= o:
                m = marks[mi]
                res[m] = ((bit, o) if m == o else (pb, po), (bit, o)); mi += 1
            nm = marks[mi] if mi < len(marks) else 1 << 62
        pb, po = bit, o
        while nb < 24 and ip < n:
            acc = (acc << 8) | src[ip]; ip += 1; nb += 8
        if nb < 9: break
        if (acc >> (nb - 1)) & 1:
            app((acc >> (nb - 9)) & 0xFF); nb -= 9; bit += 9; acc &= (1 << nb) - 1
            continue
        r = (acc >> (nb - 11)) & 0x3FF
        if r == 0: break                                   # end of stream
        if nb < 15: break
        ln = ((acc >> (nb - 15)) & 0xF) + 2; nb -= 15; bit += 15; acc &= (1 << nb) - 1
        r -= 1
        q = o - ((o - r) & 0x3FF or 0x400)                 # last output position on ring slot r
        if q < 0:                                          # ring not written yet there: zeros
            for c in range(ln):
                p = q + c
                app(out[p] if p >= 0 else 0)
        elif q + ln <= o:
            out += out[q:q + ln]
        else:
            for c in range(ln): app(out[q + c])
    end = (bit, len(out))
    for m in marks[mi:]:
        res[m] = (end, None)
    return out, end, res


def lzss_encode_span(data, a, b):
    """Tokens for data[a:b], given the decoder has already produced data[:a]. -> (int bits, bit count)"""
    heads = {}; val = 0; nbits = 0; parts = []
    for p in range(max(0, a - 1023), a):
        heads.setdefault(data[p:p + 3], []).append(p)
    i = a
    while i < b:
        bl, bs = 0, -1
        if i + 2 <= b:
            maxl = min(17, b - i)
            for p in reversed(heads.get(data[i:i + 3], ())):
                if i - p > 1023: break
                if (p & 0x3FF) == 0x3FF: continue                  # field would be 0 = end of stream
                l = 0
                while l < maxl and data[p + l] == data[i + l]: l += 1
                if l > bl:
                    bl, bs = l, p
                    if l == maxl: break
            if bl < 2:                                             # 2-byte match: nearest one
                for p in range(i - 1, max(-1, i - 1024), -1):
                    if (p & 0x3FF) != 0x3FF and data[p] == data[i] and data[p + 1] == data[i + 1]:
                        bl, bs = 2, p; break
        if bl >= 2:
            val = (val << 15) | ((((bs & 0x3FF) + 1)) << 4) | (bl - 2); nbits += 15; step = bl
        else:
            val = (val << 9) | 0x100 | data[i]; nbits += 9; step = 1
        for q in range(i, i + step):
            lst = heads.setdefault(data[q:q + 3], []); lst.append(q)
            if len(lst) > 96: del lst[:48]
        i += step
        if nbits > 1 << 16:
            parts.append((val, nbits)); val = 0; nbits = 0
    parts.append((val, nbits))
    tv, tn = 0, 0
    for v, n in parts: tv = (tv << n) | v; tn += n
    return tv, tn


def merge_ranges(ranges, reach):
    """[(lo, hi)] -> merged, where ranges closer than reach are joined"""
    out = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1] + reach: out[-1][1] = max(out[-1][1], hi)
        else: out.append([lo, hi])
    return out


def lzss_splice(comp, old, new, ranges=None, log=print):
    """Re-encode comp (decodes to old, same length as new) so it decodes to new.
    Only the tokens from just before each change to 1024 bytes after it are re-encoded."""
    if len(old) != len(new): raise ValueError('LZSS splice needs equal lengths')
    new = bytes(new)
    if ranges is None: ranges = diff_ranges(old, new)
    if not ranges: return comp
    spans = merge_ranges(ranges, 1024 + 64)          # + longest token, so re-encoded spans never overlap
    marks = sorted({lo for lo, hi in spans} | {hi + 1024 for lo, hi in spans})
    dec, end, res = lzss_decode(comp, marks)
    if bytes(dec) != bytes(old): raise ValueError('LZSS data does not decode to the expected stock data')
    del dec
    N = len(comp) * 8; big = int.from_bytes(comp, 'big')
    val, tot, cur = 0, 0, 0
    for lo, hi in spans:
        (sb, so), _ = res[lo]
        f, c = res[hi + 1024]
        eb, eo = c if c is not None else end
        mid, mn = lzss_encode_span(new, so, eo)
        n = sb - cur
        val = (val << n) | ((big >> (N - sb)) & ((1 << n) - 1)); tot += n
        val = (val << mn) | mid; tot += mn
        log(f'    LZSS: re-encoded {so:#x}..{eo:#x} ({eb - sb} bits -> {mn})')
        cur = eb
    n = N - cur
    val = (val << n) | (big & ((1 << n) - 1)); tot += n
    # the original tail held the end marker and padding; drop or add whole padding bytes as needed
    pad = (-tot) % 8; val <<= pad; tot += pad
    out = val.to_bytes(tot // 8, 'big')
    chk, _, _ = lzss_decode(out)
    if bytes(chk) != bytes(new): raise AssertionError('LZSS splice self-check failed')
    return out


def diff_ranges(a, b, gap=16):
    """byte ranges [lo, hi) where a and b differ (equal lengths); fast on mostly equal data"""
    out = []; n = len(a); step = 1 << 16; mv_a = memoryview(a); mv_b = memoryview(b)
    for s in range(0, n, step):
        e = min(n, s + step)
        if mv_a[s:e] == mv_b[s:e]: continue
        k = s
        while k < e:
            if a[k] != b[k]:
                if out and k - out[-1][1] <= gap: out[-1][1] = k + 1
                else: out.append([k, k + 1])
            k += 1
    return [tuple(x) for x in out]


# ------------------------------------------------------------------------------------------------ LZ4
def lz4_decode(src, start, end, trace=None, out=None, limit=None):
    """raw LZ4 block -> bytearray. trace: list that gets (src offset, out offset) of each sequence start.
    out: already decoded data (history) to continue from. limit: stop when a match would make out longer"""
    out = bytearray() if out is None else out; i = start
    while i < end:
        if trace is not None: trace.append((i, len(out)))
        tok = src[i]; i += 1
        ll = tok >> 4
        if ll == 15:
            while True:
                x = src[i]; i += 1; ll += x
                if x != 255: break
        out += src[i:i + ll]; i += ll
        if i >= end: break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                x = src[i]; i += 1; ml += x
                if x != 255: break
        ml += 4
        if off == 0 or off > len(out): raise ValueError(f'bad LZ4 offset at {i:#x}')
        if limit is not None and len(out) + ml > limit: raise ValueError('LZ4 data is longer than its frame says')
        s = len(out) - off
        if off >= ml: out += out[s:s + ml]
        else:
            for k in range(ml): out.append(out[s + k])
    return out


def _lz4_len(n):
    b = bytearray()
    while n >= 255: b.append(255); n -= 255
    b.append(n); return bytes(b)


def lz4_sequences(src):
    """-> [(src offset, out offset, literal count, match offset, match length)] (last: offset 0, length 0)"""
    seqs = []; i = 0; o = 0; end = len(src)
    while i < end:
        s0 = i; tok = src[i]; i += 1
        ll = tok >> 4
        if ll == 15:
            while True:
                x = src[i]; i += 1; ll += x
                if x != 255: break
        i += ll
        if i >= end:
            seqs.append((s0, o, ll, 0, 0)); break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                x = src[i]; i += 1; ml += x
                if x != 255: break
        ml += 4
        seqs.append((s0, o, ll, off, ml)); o += ll + ml
    return seqs


def _ext(n):
    return 0 if n < 15 else 1 + (n - 15) // 255


def lz4_encode_span(data, a, b, block_end):
    """Smallest LZ4 sequences (optimal parse) for data[a:b], with data[:a] as history.
    block_end: obey LZ4's end-of-block rules (last 5 bytes literals, last match starts 12+ bytes before the end)
    and finish with a literals-only sequence. Otherwise the trailing literals are returned separately, to be
    merged into the following sequence. -> (bytes, trailing literals)"""
    n = b - a
    mend = b - 5 if block_end else b
    last_start = b - 12 if block_end else b - 4
    INF = 1 << 60
    cost = [INF] * (n + 1); cost[0] = 0
    step = [None] * (n + 1)                    # (kind, start, offset)
    for i in range(n + 1):
        c = cost[i]
        if c == INF: continue
        if i < n and c + 1 < cost[i + 1]:
            cost[i + 1] = c + 1; step[i + 1] = ('L', i, 0)
        s = a + i
        if s > last_start: continue
        key = data[s:s + 4]; lo = max(0, s - 65535); hi = s + 3; cands = []
        for _ in range(24):
            p = data.rfind(key, lo, hi)
            if p < 0: break
            l = 4; mx = mend - s
            while l < mx and data[p + l] == data[s + l]: l += 1
            if l >= 4: cands.append((l, s - p))
            hi = p + 3
        if not cands: continue
        best = {}
        for l, off in cands:                   # per length the nearest offset is as good as any
            if l not in best: best[l] = off
        lmax = max(best)
        offs = sorted(best.items(), reverse=True)
        for l in range(4, lmax + 1):
            if l > 19 and l != lmax and (l - 4) % 255 != 14: continue
            off = next(o for L_, o in offs if L_ >= l) if l != lmax else best[lmax]
            j = i + l
            if j > n: break
            v = c + 3 + _ext(l - 4)
            if v < cost[j]: cost[j] = v; step[j] = ('M', i, off)
    # walk back
    path = []; i = n
    while i > 0:
        k, st, off = step[i]; path.append((k, st, i, off)); i = st
    path.reverse()
    out = bytearray(); lit = a
    for k, st, en, off in path:
        if k == 'L': continue
        s = a + st; ll = s - lit; ml = en - st - 4
        out.append((min(ll, 15) << 4) | min(ml, 15))
        if ll >= 15: out += _lz4_len(ll - 15)
        out += data[lit:s]; out += struct.pack('<H', off)
        if ml >= 15: out += _lz4_len(ml - 15)
        lit = a + en
    lits = bytes(data[lit:b])
    if block_end:
        ll = len(lits)
        out.append(min(ll, 15) << 4)
        if ll >= 15: out += _lz4_len(ll - 15)
        out += lits
        return bytes(out), b''
    return bytes(out), lits


def _reencode(payload, seqs, data, spans):
    """re-encode the sequence index spans [k, e] of payload (sorted, disjoint, not adjacent) from data"""
    pieces = []; cur = 0
    for k, e in spans:
        s_src, s_out = seqs[k][0], seqs[k][1]
        if e + 1 >= len(seqs):
            enc, _ = lz4_encode_span(data, s_out, len(data), True)
            pieces += [payload[cur:s_src], enc]; cur = len(payload)
            break
        n_src, n_out = seqs[e + 1][0], seqs[e + 1][1]
        enc, lits = lz4_encode_span(data, s_out, n_out, False)
        tok = payload[n_src]; j = n_src + 1; ll = tok >> 4
        if ll == 15:
            while True:
                x = payload[j]; j += 1; ll += x
                if x != 255: break
        nl = ll + len(lits)
        hdr = bytes([(min(nl, 15) << 4) | (tok & 15)]) + (_lz4_len(nl - 15) if nl >= 15 else b'')
        pieces += [payload[cur:s_src], enc, hdr, lits]; cur = j
    pieces.append(payload[cur:])
    return b''.join(pieces)


def lz4_splice(payload, old, new, ranges, room=None, log=print):
    """payload: raw LZ4 block decoding to old. -> new payload that decodes to new (same length).
    Re-encoded: only the sequences whose output holds a changed byte or whose match copies one.
    room: most bytes the payload may grow by; if it grows more, other windows of the frame are re-encoded
    with the optimal parser until enough bytes are won back (the data there does not change)."""
    seqs = lz4_sequences(payload)
    rl = sorted(ranges); los = [r[0] for r in rl]

    def hits(x, y):                             # does [x, y) touch a changed range?
        k = bisect.bisect_right(los, y - 1) - 1
        return k >= 0 and rl[k][1] > x
    spans = []
    for idx, (s0, o, ll, off, ml) in enumerate(seqs):
        if hits(o, o + ll + ml) or (ml and hits(o + ll - off, o + ll - off + ml)):
            if spans and idx <= spans[-1][1] + 1: spans[-1][1] = idx
            else: spans.append([idx, idx])
    res = _reencode(payload, seqs, new, spans)
    if room is not None and len(res) - len(payload) > room:
        need = len(res) - len(payload) - room; won = 0; W = 48
        seqs = lz4_sequences(res); k = 0
        while won < need and k + W + 1 < len(seqs):
            trial = _reencode(res, seqs, new, [[k, k + W - 1]])
            if len(trial) < len(res):
                won += len(res) - len(trial); res = trial; seqs = lz4_sequences(res)
            k += W + 1
        log(f'    frame had no room: re-encoded other windows to win back {won} bytes')
    if bytes(lz4_decode(res, 0, len(res))) != bytes(new): raise AssertionError('LZ4 splice self-check failed')
    return res


# ------------------------------------------------------------------------------------------------ OS frames
SLOT = 0x400000
MAX_IMAGE = 0x20000000          # CE maps its kernel image in a 512 MiB address range


def sum32(b):
    b = bytes(b) + b'\0' * (-len(b) % 4)
    return sum(struct.unpack(f'<{len(b) // 4}I', b)) & 0xFFFFFFFF


def frames_parse(blk):
    """-> list of dict(slot, end, usize, fsize, nk) and the joined decoded image"""
    fr = []; img = bytearray()
    for f in range(0, len(blk), SLOT):
        end = min(f + SLOT, len(blk))
        c, u, s = struct.unpack_from('<3I', blk, f)
        if sum32(blk[f + 4:end]) != c: raise ValueError(f'frame at {f:#x}: checksum mismatch')
        if len(img) + u > MAX_IMAGE: raise ValueError(f'frame at {f:#x}: ROM image too big')
        seg = lz4_decode(blk, f + 12, f + s, limit=u)
        if len(seg) != u: raise ValueError(f'frame at {f:#x}: size mismatch')
        fr.append(dict(slot=f, end=end, usize=u, fsize=s, nk=len(img))); img += seg
    return fr, img


def frames_splice(blk, fr, old_img, new_img, log=print):
    out = bytearray(blk)
    for x in fr:
        a, b = x['nk'], x['nk'] + x['usize']
        rng = diff_ranges(old_img[a:b], new_img[a:b])          # frame-local offsets
        if not rng: continue
        f, end = x['slot'], x['end']
        pay = lz4_splice(blk[f + 12:f + x['fsize']], old_img[a:b], new_img[a:b], rng, (end - f) - x['fsize'], log)
        fs = 12 + len(pay)
        if fs > end - f: raise ValueError(f'frame at {f:#x} no longer fits its slot')
        slot = bytearray(blk[f:end]); slot[12:fs] = pay
        struct.pack_into('<II', slot, 4, x['usize'], fs)
        struct.pack_into('<I', slot, 0, sum32(slot[4:]))
        out[f:end] = slot
        log(f'    frame @{f:#x}: payload {x["fsize"] - 12:#x} -> {len(pay):#x} bytes (slot room {end - f - fs:#x})')
    return bytes(out)


# ------------------------------------------------------------------------------------------------ CE ROM (nk)
class CeRom:
    """Windows CE ROM image (nk). Finds modules (exe/dll) and files and the image ranges they occupy."""
    def __init__(s, img):
        s.d = img
        if img[0x40:0x44] != b'ECEC': raise ValueError('no ECEC ROM signature')
        s.romhdr = struct.unpack_from('<I', img, 0x44)[0]
        s.base = None                     # image start VA = ROMHDR.physfirst; find the base where that holds
        for base in range(s.romhdr & ~0xFFFFFF, max(0, (s.romhdr & ~0xFFFFFF) - 0x20000000), -0x1000000):
            o = s.romhdr - base
            if 0 <= o <= len(img) - 0x54 and struct.unpack_from('<I', img, o + 8)[0] == base:
                s.base = base; break
        if s.base is None: raise ValueError('ROM base not found')
        o = s.off(s.romhdr)
        f = struct.unpack_from('<17I', img, o)
        s.nmods, s.nfiles = f[4], f[12]
        s.toc = o + 0x54

    def off(s, va): return va - s.base

    def cstr(s, va):
        o = s.off(va); return bytes(s.d[o:s.d.find(b'\0', o)]).decode('latin1')

    def module(s, name):
        """-> list of (image offset, length, rva) of the module's sections"""
        for k in range(s.nmods):
            attr, t1, t2, size, nm, e32, o32, load = struct.unpack_from('<8I', s.d, s.toc + 32 * k)
            if s.cstr(nm).lower() != name.lower(): continue
            objcnt = struct.unpack_from('<H', s.d, s.off(e32))[0]
            secs = []
            for j in range(objcnt):
                vsize, rva, psize, dataptr, realaddr, flags = struct.unpack_from('<6I', s.d, s.off(o32) + 24 * j)
                if psize and not flags & 0x2000:                   # skip compressed sections
                    secs.append((s.off(dataptr), min(psize, vsize), rva))
            return secs
        raise KeyError(f'module {name} not in the ROM')

    def file(s, name):
        ft = s.toc + 32 * s.nmods
        for k in range(s.nfiles):
            attr, t1, t2, rs, cs, nm, load = struct.unpack_from('<7I', s.d, ft + 28 * k)
            if s.cstr(nm).lower() == name.lower():
                if rs != cs: raise ValueError(f'{name} is stored compressed in the ROM')
                return [(s.off(load), rs, 0)]
        raise KeyError(f'file {name} not in the ROM')


# ------------------------------------------------------------------------------------------------ FAT32
class Fat32:
    """Read-only FAT32 over a bytes-like volume; maps files to their byte ranges in the volume."""
    def __init__(s, vol):
        s.v = vol
        bps = struct.unpack_from('<H', vol, 11)[0]; spc = vol[13]
        rsv = struct.unpack_from('<H', vol, 14)[0]; nfat = vol[16]
        fatsz = struct.unpack_from('<I', vol, 36)[0]
        s.root = struct.unpack_from('<I', vol, 44)[0]
        s.fat = rsv * bps; s.data = (rsv + nfat * fatsz) * bps; s.cs = spc * bps

    def chain(s, c):
        out = []
        while 2 <= c < 0x0FFFFFF8:
            if len(out) > (s.data - s.fat) // 4: raise ValueError('FAT cluster chain loops')
            out.append(c); c = struct.unpack_from('<I', s.v, s.fat + 4 * c)[0] & 0x0FFFFFFF
        return out

    def extents(s, c, size):
        """file -> [(volume offset, length)]"""
        out = []; left = size
        for x in s.chain(c):
            if left <= 0: break
            o = s.data + (x - 2) * s.cs; n = min(s.cs, left)
            if out and out[-1][0] + out[-1][1] == o: out[-1][1] += n
            else: out.append([o, n])
            left -= n
        if left > 0: raise ValueError('FAT cluster chain is shorter than the file')
        return [tuple(e) for e in out]

    def walk(s, c=None, path='', seen=None):
        c = s.root if c is None else c
        seen = set() if seen is None else seen
        if c in seen: raise ValueError(f'FAT directory loop at {path}')
        seen.add(c)
        d = b''.join(bytes(s.v[s.data + (x - 2) * s.cs:s.data + (x - 1) * s.cs]) for x in s.chain(c))
        lfn = []
        for i in range(0, len(d), 32):
            e = d[i:i + 32]
            if e[0] == 0: break
            if e[0] == 0xE5: lfn = []; continue
            if e[11] == 0x0F: lfn.insert(0, e[1:11] + e[14:26] + e[28:32]); continue
            if e[11] & 0x08: lfn = []; continue
            if lfn: name = b''.join(lfn).decode('utf-16le', 'ignore').split('\x00')[0]
            else:
                n = e[0:8].decode('latin1').rstrip(); x = e[8:11].decode('latin1').rstrip()
                name = n + ('.' + x if x else '')
            lfn = []
            if name in ('.', '..'): continue
            cl = (struct.unpack_from('<H', e, 20)[0] << 16) | struct.unpack_from('<H', e, 26)[0]
            size = struct.unpack_from('<I', e, 28)[0]
            if e[11] & 0x10: yield from s.walk(cl, path + '/' + name, seen)
            else: yield path + '/' + name, size, cl

    def find(s, name):
        hits = [(p, size, cl) for p, size, cl in s.walk() if p.lower().endswith('/' + name.lower())]
        if len(hits) != 1: raise KeyError(f'{name}: {len(hits)} files with that name on the volume')
        return hits[0]


# ------------------------------------------------------------------------------------------------ patching
class Region:
    """A file or module: a list of (image offset, length) pieces seen as one contiguous byte string."""
    def __init__(s, img, pieces, name):
        s.img, s.name = img, name
        s.pieces = [(o, n) for o, n, *_ in pieces]
        s.data = b''.join(bytes(img[o:o + n]) for o, n in s.pieces)

    def to_img(s, k):
        for o, n in s.pieces:
            if k < n: return o + k
            k -= n
        raise IndexError(k)


def apply(img, region, pid, pattern, old, new, why, at=0, log=print):
    """Find pattern (hex, '??' = any byte) in the region exactly once; at +at, bytes old -> new."""
    pat = pattern.replace(' ', '')
    toks = [pat[i:i + 2] for i in range(0, len(pat), 2)]
    fixed = max((t for t in ''.join('.' if t == '??' else 'x' for t in toks).split('.')), key=len)
    k0 = ''.join('.' if t == '??' else 'x' for t in toks).find(fixed)
    anchor = bytes.fromhex(''.join(toks[k0:k0 + len(fixed)]))
    hits = []; d = region.data; i = d.find(anchor)
    while i >= 0:
        st = i - k0
        if st >= 0 and st + len(toks) <= len(d) and all(t == '??' or d[st + j] == int(t, 16) for j, t in enumerate(toks)):
            hits.append(st)
        i = d.find(anchor, i + 1)
    if len(hits) != 1:
        raise SystemExit(f'[{pid}] {region.name}: pattern found {len(hits)} times (need exactly 1). '
                         'Either the input is not a stock file (already patched?) or this firmware build differs from the one '
                         'the guide was written for: stop here.')
    old_b, new_b = bytes.fromhex(old.replace(' ', '')), bytes.fromhex(new.replace(' ', ''))
    k = hits[0] + at
    cur = bytes(region.data[k:k + len(old_b)])
    if cur == new_b:
        log(f'  [{pid}] {region.name}+{k:#x}: already patched'); return
    if cur != old_b:
        raise SystemExit(f'[{pid}] {region.name}+{k:#x}: expected {old_b.hex()}, found {cur.hex()}')
    for j in range(len(new_b)):
        img[region.to_img(k + j)] = new_b[j]
    log(f'  [{pid}] {region.name}+{k:#x}: {old_b.hex()} -> {new_b.hex()}  {why}')
