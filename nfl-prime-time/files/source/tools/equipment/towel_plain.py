"""The plain white towel: the same cloth as towel_art.py, without the shield and the maker's mark, so it needs no game files.
towel_plain.py <Towels pack folder>"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
L, W, S = 1000, 380, 2
def terry(w, h, seed):
    r = np.random.default_rng(seed)
    def n(q):
        a = np.asarray(Image.fromarray((128 + r.normal(0, 40, (h, w))).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(q))).astype(np.float32)
        return (a - a.mean()) / max(a.std(), .5)
    f, g = n(1.0), n(12)
    return 234 + f * 3.8 + g * .7
towel = terry(W, L, 1)
for y, d in ((int(L * .925), 16), (int(L * .985), 12), (int(L * .935), 6)): towel[y:y + 2] -= d          # the hem's seams
x = np.abs(np.linspace(-1, 1, W)); towel -= (np.clip((x - .9) / .1, 0, 1) ** 2 * 16)[None]
towel = np.repeat(towel[..., None], 3, 2) * np.array([.995, .998, 1.012])
art = Image.fromarray(towel.clip(0, 255).astype(np.uint8)).resize((W * S, L * S), Image.BICUBIC).resize((W, L), Image.LANCZOS)
plain = terry(1000, 380, 3)
def page(a, b):
    q = np.repeat(np.repeat(b[:1, :1], 1024, 0), 1024, 1); q[16:396, 12:1012] = a; q[:16] = q[16]; q[396:438] = q[395]; q[480:860, 12:1012] = b; q[438:480] = q[480]; q[860:] = q[859]; q[:, :12] = q[:, 12:13]; q[:, 1012:] = q[:, 1011:1012]; return q
white = page(np.asarray(art).transpose(1, 0, 2), np.repeat(plain[..., None], 3, 2).clip(0, 255).astype(np.uint8))
def bumps(h, deep):
    gx = np.gradient(h, axis=1) * deep; gy = np.gradient(h, axis=0) * deep; k = 1 / np.sqrt(gx * gx + gy * gy + 1); return np.stack([128 - 127 * gx * k, 128 - 127 * gy * k, 128 + 127 * k], -1).clip(0, 255).astype(np.uint8)
os.makedirs(sys.argv[1], exist_ok=True)
for n, a in (('C25EF6B412498C92_towel_00_white', white), ('6F9A8491E6A274C5_towel_01_bumps', page(bumps(towel[..., 1].T, .05), bumps(plain, .05)))):   # the names: see save() in towel_art.py
    f = os.path.join(sys.argv[1], n + '.png'); Image.fromarray(a).save(f, optimize=True); open(f + '.hires', 'w').close()
