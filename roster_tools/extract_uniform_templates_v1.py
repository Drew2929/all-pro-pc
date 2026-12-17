"""Decode APF 2K8 uniform templates (jersey/shoulder/pants/sock/helmet/number/glove/shoe/font) to PNG previews (v1).
Reads the game's 0A archive (via crest_hashes_v2.Arc / layers), untiles Xenos 2D textures and decodes DXT/BC.
Also records each texture's emulator hash (FNV-1a of the base level) so templates can be matched to dumps.
usage: python extract_uniform_templates_v1.py <game_dir> <out_dir> [families...]
"""
import json, os, struct, sys, zlib
import numpy as np
from PIL import Image
import texture2ddecoder as t2d

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crest_hashes_v2 import Arc, layers, fnv

COUNTS = {'jersey': 24, 'shoulder': 24, 'pants': 24, 'sock': 24, 'helmet': 24, 'number': 24,
          'glove': 3, 'shoe': 11, 'font': 11}


def tiled_offset(x, y, pitch_aligned, log2_bpb):
    outer = (((y >> 5) * (pitch_aligned >> 5) + (x >> 5)) << 6)
    inner = (((y >> 1) & 7) << 3) | (x & 7)
    oib = (outer | inner) << log2_bpb
    bank = (y >> 4) & 1
    pipe = ((x >> 3) & 3) ^ (((y >> 3) & 1) << 1)
    return ((y & 1) << 4) | (pipe << 6) | (bank << 11) | (oib & 0xF) | (((oib >> 4) & 1) << 5) | \
        (((oib >> 5) & 7) << 8) | ((oib >> 8) << 12)


def untile(src, wb, hb, pitch_blocks, bpb):
    pa = (pitch_blocks + 31) // 32 * 32
    log2 = bpb.bit_length() - 1
    y, x = np.mgrid[0:hb, 0:wb]
    off = tiled_offset(x, y, pa, log2).astype(np.int64)
    a = np.frombuffer(src, np.uint8)
    idx = off[..., None] + np.arange(bpb)
    idx = np.clip(idx, 0, len(a) - 1)
    return a[idx].reshape(hb, wb, bpb)


def endian_swap(blocks, mode):
    b = blocks.reshape(-1)
    if mode == 1:
        return b.reshape(-1, 2)[:, ::-1].reshape(blocks.shape)
    if mode == 2:
        return b.reshape(-1, 4)[:, ::-1].reshape(blocks.shape)
    if mode == 3:
        return b.reshape(-1, 2, 2)[:, ::-1, :].reshape(blocks.shape)
    return blocks


def decode(meta, vram):
    d0, d1, d2 = struct.unpack_from('>3I', meta, 0x94)
    tiled = bool(d0 >> 31)
    pitch = ((d0 >> 22) & 0x1FF) << 5
    fmt = d1 & 0x3F
    endian = (d1 >> 6) & 3
    w = (d2 & 0x1FFF) + 1
    h = ((d2 >> 13) & 0x1FFF) + 1
    info = {18: (4, 8, 'bc1'), 19: (4, 16, 'bc2'), 20: (4, 16, 'bc3'), 59: (4, 8, 'bc4'), 49: (4, 16, 'bc5'),
            6: (1, 4, 'rgba8'), 15: (1, 2, '4444')}
    if fmt not in info:
        return None, dict(w=w, h=h, fmt=fmt)
    bw, bpb, kind = info[fmt]
    wb, hb = (w + bw - 1) // bw, (h + bw - 1) // bw
    pb = max((pitch + bw - 1) // bw, wb)
    if tiled:
        blocks = untile(vram, wb, hb, pb, bpb)
    else:
        a = np.frombuffer(vram, np.uint8)[:pb * hb * bpb].reshape(hb, pb, bpb)
        blocks = a[:, :wb]
    blocks = np.ascontiguousarray(endian_swap(np.ascontiguousarray(blocks), endian))
    raw = blocks.tobytes()
    if kind == 'bc1':
        img = np.frombuffer(t2d.decode_bc1(raw, wb * 4, hb * 4), np.uint8).reshape(hb * 4, wb * 4, 4)[..., [2, 1, 0, 3]]
    elif kind == 'bc2':
        img = np.frombuffer(t2d.decode_bc2(raw, wb * 4, hb * 4), np.uint8).reshape(hb * 4, wb * 4, 4)[..., [2, 1, 0, 3]]
    elif kind == 'bc3':
        img = np.frombuffer(t2d.decode_bc3(raw, wb * 4, hb * 4), np.uint8).reshape(hb * 4, wb * 4, 4)[..., [2, 1, 0, 3]]
    elif kind == 'bc4':
        g = np.frombuffer(t2d.decode_bc4(raw, wb * 4, hb * 4), np.uint8).reshape(hb * 4, wb * 4, 4)[..., 2]
        img = np.dstack([g, g, g, np.full_like(g, 255)])
    elif kind == 'bc5':
        img = np.frombuffer(t2d.decode_bc5(raw, wb * 4, hb * 4), np.uint8).reshape(hb * 4, wb * 4, 4)[..., [2, 1, 0, 3]]
    elif kind == 'rgba8':
        a = blocks.reshape(hb, wb, 4)
        img = a[..., [1, 2, 3, 0]]  # ARGB -> RGBA
    else:
        v = blocks.reshape(hb, wb, 2).astype(np.uint16)
        v = (v[..., 0] << 8) | v[..., 1]
        img = np.dstack([(v >> 8) & 15, (v >> 4) & 15, v & 15, (v >> 12) & 15]).astype(np.uint8) * 17
    return Image.fromarray(np.ascontiguousarray(img[:h, :w]), 'RGBA'), dict(w=w, h=h, fmt=fmt, tiled=tiled)


def main():
    game, out = sys.argv[1], sys.argv[2]
    fams = sys.argv[3:] or list(COUNTS)
    os.makedirs(out, exist_ok=True)
    arc = Arc(game)
    report = {}
    for fam in fams:
        for n in range(COUNTS[fam]):
            name = f'uniform_{fam}_{n:02d}.iff'
            idx = arc.byname.get(zlib.crc32(name.upper().encode()) & 0xFFFFFFFF)
            if idx is None:
                continue
            files = layers(arc, idx)
            for fid, parts in files.items():
                meta = parts.get(0, b'')
                if len(meta) < 0xA0 or 1 not in parts:
                    continue
                try:
                    img, info = decode(meta, parts[1])
                except Exception as e:
                    print(name, hex(fid), 'decode error', e); continue
                base_len = struct.unpack_from('>I', meta, 0x70)[0]
                info['hash'] = '%016X' % fnv(parts[1][:base_len]) if base_len <= len(parts[1]) else None
                key = f'{fam}_{n:02d}_{fid:08x}'
                report[key] = info
                if img is not None:
                    im = img.copy(); im.thumbnail((512, 512))
                    im.save(os.path.join(out, key + '.png'))
            print(fam, n, len(files), flush=True)
    json.dump(report, open(os.path.join(out, '_templates.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
