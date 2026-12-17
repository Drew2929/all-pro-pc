"""(textlogo variant v1) Crest number -> emulator texture hash (v1).
Reads the game's 0A archive index, finds uniform_logo_NN.iff (N=0..117) by CRC32 name,
decompresses the logo_l0 / logo_l1 TXTR parts and computes the same FNV-1a hash
the ReXGlue texture-replacement uses (8 bytes at a time, little-endian words) over the base level.
Also writes a preview PNG of each layer (4_4_4_4 decoded, tiling ignored if linear).
usage: python crest_hashes_v1.py <dir with 0A,0B,1A,1B> <out_dir>
"""
import json, os, struct, sys, zlib

MAGIC = 0xAA00B3BF
IFF_MAGIC = 0xFF3BEF94
H7A_MAGIC = 0x0E4837C3
L0, L1 = 0xEF64C05C, 0x0
M = (1 << 64) - 1


def fnv(data):
    h = 0xCBF29CE484222325
    n = len(data) // 8
    for v in struct.unpack_from('<%dQ' % n, data):
        h = ((h ^ v) * 0x100000001B3) & M
    for b in data[n * 8:]:
        h = ((h ^ b) * 0x100000001B3) & M
    return h


def h7a(data, size, shift):
    out = bytearray(size); s = t = 0
    dm = (1 << shift) - 1; lm = (1 << (16 - shift)) - 1
    while s < len(data) and t < size:
        d = data[s]; s += 1
        for _ in range(8):
            if t >= size: break
            if d & 1:
                w = (data[s] << 8) | data[s + 1]; s += 2
                dist = w & dm; ln = ((w >> shift) & lm) + 3
                for _ in range(ln):
                    out[t] = out[t - dist]; t += 1
            else:
                out[t] = data[s]; s += 1; t += 1
            d >>= 1
    assert t == size
    return bytes(out)


class Arc:
    def __init__(self, root):
        f = open(os.path.join(root, '0A'), 'rb')
        magic, self.align, npack, _, nent, _ = struct.unpack('>6I', f.read(0x18))
        assert magic == MAGIC
        self.packs = []; start = 0
        for _ in range(npack):
            sz, _, nm = struct.unpack('>II8s', f.read(16))
            name = nm.decode('utf-16-be').split('\0')[0]
            self.packs.append((start, sz * self.align, open(os.path.join(root, name), 'rb')))
            start += sz * self.align
        self.entries = [struct.unpack('>III', f.read(12)) for _ in range(nent)]
        self.byname = {e[0]: i for i, e in enumerate(self.entries)}

    def read(self, idx, off, size):
        _, ob, _ = self.entries[idx]
        v = ob * self.align + off; out = b''
        for st, ln, fh in self.packs:
            if size <= 0: break
            if st <= v < st + ln:
                n = min(size, st + ln - v); fh.seek(v - st); out += fh.read(n)
                v += n; size -= n
        return out


def layers(arc, idx):
    hdr = arc.read(idx, 0, 0x20)
    magic, hsize, flen, _, nblk, _, nfile, _ = struct.unpack('>8I', hdr)
    assert magic == IFF_MAGIC
    h = arc.read(idx, 0, hsize)
    blocks = [struct.unpack_from('>8I', h, 0x20 + 0x20 * i) for i in range(nblk)]
    cur = 0x20 + 0x20 * nblk + 4 * nfile
    files = []
    for _ in range(nfile):
        fid, th, cnt = struct.unpack_from('>3I', h, cur)
        offs = struct.unpack_from('>%dI' % cnt, h, cur + 12); cur += 12 + 4 * cnt
        files.append((fid, offs))
    dec = []
    for b in blocks:
        _, _, _, ulen, _, start, clen, _ = b
        if ulen == clen:
            dec.append(arc.read(idx, start, ulen))
        else:
            raw = arc.read(idx, start, clen)
            m, ul, cl, unk, shift = struct.unpack_from('>5I', raw)
            assert m == H7A_MAGIC
            dec.append(h7a(raw[0x14:], ulen, shift))
    res = {}
    for bi in range(nblk):
        present = sorted([(f[1][bi], f[0]) for f in files if len(f[1]) > bi and f[1][bi] != 0xFFFFFFFF])
        for k, (o, fid) in enumerate(present):
            end = present[k + 1][0] if k + 1 < len(present) else len(dec[bi])
            res.setdefault(fid, {})[bi] = dec[bi][o:end]
    return res


def main():
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    arc = Arc(root)
    table = {}
    for n in range(206):
        name = 'uniform_textlogo_%02d.iff' % n
        idx = arc.byname.get(zlib.crc32(name.upper().encode()) & 0xFFFFFFFF)
        if idx is None:
            print(n, 'missing'); continue
        L = layers(arc, idx)
        row = {'outer': idx}
        for fid, tag in ((L0, 'l0'),):
            parts = L.get(fid)
            if not parts: continue
            meta = parts[0]
            base_len = struct.unpack_from('>I', meta, 0x70)[0]
            fetch = struct.unpack_from('>6I', meta, 0x94)
            w = (fetch[2] & 0x1FFF) + 1; hh = ((fetch[2] >> 13) & 0x1FFF) + 1
            vram = parts.get(1, b'')
            hs = {}
            for ln in sorted({base_len, w * hh * 2, len(vram)}):
                if 0 < ln <= len(vram):
                    hs[ln] = '%016X' % fnv(vram[:ln])
            row[tag] = {'w': w, 'h': hh, 'base_len': base_len, 'vram_len': len(vram),
                        'tiled': bool(fetch[0] >> 31), 'fmt': fetch[1] & 0x3F, 'hashes': hs}
            open(os.path.join(out, 'textlogo%03d_%s.bin' % (n, tag)), 'wb').write(vram[:base_len])
        table[n] = row
        print(n, json.dumps(row))
    json.dump(table, open(os.path.join(out, 'textlogo_hashes_v1.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
