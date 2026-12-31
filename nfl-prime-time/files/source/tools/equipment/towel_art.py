"""The towel's picture, put into the unused strip at the top of every team's pants pictures: white terry cloth, with the shield and the maker's
mark that are already in the owner's own game files (Collar Logo pack, trousers). towel_art.py <Team Uniforms folder> <originals> <collar shield png>"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
uni, orig, shield, out = sys.argv[1:5]
L, W, S = 1000, 380, 2                      # length, width in the strip; drawn 4 times as large
rng = np.random.default_rng(8)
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
base = Image.fromarray(towel.clip(0, 255).astype(np.uint8)).resize((W * S, L * S), Image.BICUBIC).convert('RGBA')
sh = Image.open(shield).convert('RGBA'); a = np.asarray(sh); print('shield', a.shape, a[..., 3].min(), a[..., 3].max())
# the shield inside the collar patch: everything white that touches the patch's own ground is left out
q = Image.new('RGB', sh.size, (255, 255, 255)); q.paste(sh, (0, 0), sh); g = np.asarray(q).astype(int)
col = (g.max(2) - g.min(2)) > 60; ys, xs = np.where(col); q = q.crop((xs.min() - 3, ys.min() - 3, xs.max() + 4, ys.max() + 4)); print('shield', q.size)
q = q.resize((q.width * 4, q.height * 4), Image.LANCZOS); v = np.asarray(q).astype(int); blue = (v[..., 2] - v[..., 0] > 60)
k = np.zeros(blue.shape, np.uint8)
mid = blue.shape[1] // 2
for y in range(blue.shape[0]):
    xs = np.where(blue[y])[0]
    if len(xs) > 3: k[y, xs.min():xs.max() + 1] = 255
al = Image.fromarray(k).filter(ImageFilter.GaussianBlur(1.5)); sh = q.convert('RGBA'); sh.putalpha(al)
hh = int(4.6 * 33.3 * S); sh = sh.resize((int(hh * sh.width / sh.height), hh), Image.LANCZOS)
base.alpha_composite(sh, (int(W * S * .53 - sh.width / 2), int(L * S * .29)))
src = [k for k in os.listdir(orig) if k.startswith('Browns')][0]
c = np.asarray(Image.open(os.path.join(orig, src, 'pants_away.png')).convert('L').crop((1160, 540, 1400, 665))).astype(np.float32)
bg = np.percentile(c, 90); m = np.clip((bg - 18 - c) / (bg - 18 - 45), 0, 1)
mk = Image.fromarray((m * 255).astype(np.uint8)).resize((c.shape[1] * 6, c.shape[0] * 6), Image.BICUBIC).rotate(-6, Image.BICUBIC).filter(ImageFilter.GaussianBlur(5))
mk = mk.point(lambda v: max(0, min(255, int((v - 100) * 5)))); mk = mk.crop(mk.getbbox()); ww = int(6.4 * 33.3 * S); mk = mk.resize((ww, int(mk.height * ww / mk.width)), Image.LANCZOS)
ink = Image.new('RGBA', mk.size, (22, 22, 24, 255)); ink.putalpha(mk); base.alpha_composite(ink, (int(W * S * .10), int(L * S * .775)))
art = base.convert('RGB').resize((W, L), Image.LANCZOS); art.save('towel_art_preview.png')
import xxhash
from towel import picture_bytes
plain = terry(1000, 380, 3); mask = np.asarray(ink.getchannel('A'))
def page(a, b):
    q = np.repeat(np.repeat(b[:1, :1], 1024, 0), 1024, 1); q[16:396, 12:1012] = a; q[:16] = q[16]; q[396:438] = q[395]; q[480:860, 12:1012] = b; q[438:480] = q[480]; q[860:] = q[859]; q[:, :12] = q[:, 12:13]; q[:, 1012:] = q[:, 1011:1012]; return q
white = page(np.asarray(art).transpose(1, 0, 2), np.repeat(plain[..., None], 3, 2).clip(0, 255).astype(np.uint8))
# for the team's color: red = the cloth, green = what stays white (shield, mark), blue unused
g = np.zeros((L * S, W * S), np.float32); w = np.asarray(sh.convert('RGB')).astype(np.float32); al = np.asarray(sh.getchannel('A')).astype(np.float32) / 255
lum = (w.min(2) / 255) * al; edge = np.clip(al * 1.0 - 0, 0, 1)
x0, y0 = int(W * S * .53 - sh.width / 2), int(L * S * .29); g[y0:y0 + sh.height, x0:x0 + sh.width] = np.maximum(lum, 0)
ring = np.asarray(sh.getchannel('A').filter(ImageFilter.MaxFilter(9))).astype(np.float32) / 255 - np.asarray(sh.getchannel('A').filter(ImageFilter.MinFilter(5))).astype(np.float32) / 255
g[y0:y0 + sh.height, x0:x0 + sh.width] = np.maximum(g[y0:y0 + sh.height, x0:x0 + sh.width], ring.clip(0, 1))
g[int(L * S * .775):int(L * S * .775) + mk.height, int(W * S * .10):int(W * S * .10) + mk.width] = np.asarray(mk).astype(np.float32) / 255
g = np.asarray(Image.fromarray((g * 255).clip(0, 255).astype(np.uint8)).resize((W, L), Image.LANCZOS)).astype(np.float32) / 255
os.makedirs(out, exist_ok=True)
def save(k, name, a):
    key = '%016X' % xxhash.xxh3_64_intdigest(picture_bytes(k), 20 | 256 << 8 | 256 << 24 | 1 << 40); f = f"{out}/{key}_towel_{k:02d}_{name}.png"; Image.fromarray(a).save(f); open(f + '.hires', 'w').close()
save(0, 'white', white)
# the cloth's own bumps: loops, the sewn hem, the rolled edges
def bumps(h, deep):
    gx = np.gradient(h, axis=1) * deep; gy = np.gradient(h, axis=0) * deep; k = 1 / np.sqrt(gx * gx + gy * gy + 1); return np.stack([128 - 127 * gx * k, 128 - 127 * gy * k, 128 + 127 * k], -1).clip(0, 255).astype(np.uint8)
h1 = towel[..., 1].transpose(1, 0) if towel.ndim == 3 else towel.T
save(1, 'bumps', page(bumps(h1, .05), bumps(plain, .05)))
