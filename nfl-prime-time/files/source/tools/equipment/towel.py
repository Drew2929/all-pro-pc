"""Hand towels at the belt (Drew's picture, 26 Dec 2026): a white towel folded in three, hung over the belt at the front, on the hip or at
the back. Six pieces, apf_towel_front_l / _side_l / _back_l (white) and _fronts_l / _sides_l / _backs_l (team color), of which a player shows one or none (src/equipment_editor.cpp decides). They wear
the trousers' material with a picture of their own (towel_art.py).
Six places along the towel are moved by the game (src/npt_towel.cpp): each piece's draw has a bone list of its own (build_equipment.py)."""
import math, struct
import build_equipment as B

PANTS = 0xC1876E09
PLACES = 6
NAMES = ('towel_front_l', 'towel_side_l', 'towel_back_l', 'towel_fronts_l', 'towel_sides_l', 'towel_backs_l')     # the last three: in the team's color
ANGLE = (30.0, 64.0, 150.0)          # round the body, from straight ahead towards the right hip (x < 0)
LENGTH = (31.0, 32.0, 29.5)
TOP_Y = (3.4, 3.4, 3.6)
CENTRE_Z = 1.5
# the picture (pack Towels): 1024 x 1024, the towel lying on its side, below it plain cloth
ART = 1024.0; ART_X, ART_LONG, ART_Y, ART_WIDE = 12.0, 1000.0, 16.0, 380.0
PLAIN_X, PLAIN_LONG = 12.0, 1000.0; PLAIN_Y, PLAIN_WIDE = 480.0, 380.0
CHAIN = {}; CLOTH = {}                 # CLOTH: the trousers' own points under the towel, with their bones
PICTURE_NAME = 0x4E505450
PICTURE = bytes.fromhex('4b61eef1000000001a2001541a2001540000000000000000040000001a200154000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000010001004cc1070100010000010001000000000004a00100010000000100000020000300000001000000000000000000000000ffff0000ffff0000820000fe00000054001fe0ff00a80d100000018300010a0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000')       # a 256 x 256 DXT5 picture's record
PICTURES = 33                        # white, then the 32 teams' colors in the order of the pack's texture slots (TEAM_SLOTS.csv)
# One stretch of bytes for all of them: picture k starts k * 4 KB further on, so each has its own fingerprint and none needs room of its own.
def picture_store(): return b''.join((b'NFLPRIMETOWL' + bytes([p, p ^ 0x5a, 0x33, 7])) * 256 for p in range(PICTURES + 0x21))
def picture_bytes(k): return picture_store()[k * 4096:k * 4096 + 0x10000]

def sheets(length, fine):
    """The three folded panels as closed pads: rows (down 0..1, across cm, out cm), art or plain uv, triangles."""
    nu, nt = (15, 17) if fine else (9, 9)
    rows, uv, tris = [], [], []
    U = [-math.cos(math.pi * k / (nu - 1)) for k in range(nu)]
    U = [.55 * u + .45 * (-1 + 2 * k / (nu - 1)) for k, u in enumerate(U)]
    T = [(1 - math.cos(math.pi * (.08 + .92 * i / (nt - 1)))) / 2 for i in range(nt)]; T = [(t - T[0]) / (T[-1] - T[0]) for t in T]
    #        out   offset  width  longer  lean   thick  seed  picture
    panels = ((.25, -.55, .97, -.045, -.10, .26, 2.3, False), (.80, .95, .96, .018, .35, .27, 4.1, False), (1.45, 0., 1., 0., 0., .33, .7, True))
    for out, off, wide, longer, lean, thick, seed, art in panels:
        base = len(rows); ring = 2 * nu
        for t in T:
            half_w = (4.35 + 1.35 * t ** .85) * wide
            for k in range(ring):
                front = k < nu; u = U[k if front else ring - 1 - k]
                end = math.sqrt(max(.05, 1 - max(0., (t - .955) / .045) ** 2)); h = thick * (.8 + .2 * min(1, t * 3)) * math.sqrt(max(.06, 1 - abs(u) ** 7)) * end
                h += (.07 if .925 < t < .985 else 0.) * (1 - abs(u) ** 8)                       # the sewn hem
                loose = t * t                                                                      # the panels open a little at the bottom
                curl = loose * (.38 * math.sin(u * 2.1 + seed) + .16 * math.sin(u * 4.3 - seed)) + .10 * math.sin(t * 5 + u * 1.6 + seed) * t
                x = off * (.35 + .65 * t) + lean * t + u * half_w + .12 * math.sin(t * 4.2 + seed)
                y = t * (1 + longer) + .010 * loose * math.sin(u * 1.7 + seed) + .004 * u * t
                rows.append((y, x, out * (.62 + .55 * t) + curl + (h if front else -h)))
                a = (u + 1) / 2
                if art and front: uv.append(((ART_X + t * ART_LONG) / ART, (ART_Y + a * ART_WIDE) / ART))
                else: uv.append(((PLAIN_X + t * PLAIN_LONG) / ART, (PLAIN_Y + a * PLAIN_WIDE) / ART))
        for i in range(nt - 1):
            for k in range(ring):
                a, b = base + i * ring + k, base + i * ring + (k + 1) % ring; tris += [(a, b, a + ring), (b, b + ring, a + ring)]
        for i, top in ((0, 1), (nt - 1, 0)):
            for k in range(nu - 1):
                a, b, c, d = base + i * ring + k, base + i * ring + k + 1, base + i * ring + ring - 1 - k, base + i * ring + ring - 2 - k
                tris += [(a, c, b), (b, c, d)] if top else [(a, b, c), (b, d, c)]
    return rows, uv, tris, nt

def add(m, out):
    for k in range(6): piece(m, out, k % 3, k // 3)

def piece(m, out, place, team=0):
    pants = [i for i, d in enumerate(m.draws) if d[8] == m.material(PANTS)][0]
    d = m.draws[pants]; body = m.vertices[d[5]:d[5] + d[6]]; attr = 1 if len(m.streams) == 2 else 0; base = 0 if attr else 8
    w = math.radians(ANGLE[place]); ahead = (-math.sin(w), 0., math.cos(w)); across = (math.cos(w), 0., math.sin(w)); length = LENGTH[place]
    flat = [((v.position[0] * across[0] + (v.position[2] - CENTRE_Z) * across[2]), v.position[1], (v.position[0] * ahead[0] + (v.position[2] - CENTRE_Z) * ahead[2]), v) for v in body]
    flat = [f for f in flat if f[2] > 5]
    top_y = max(f[1] for f in flat if abs(f[0]) < 3.5) - .8                                # the waistband's edge: that is where it is tucked in
    tri = []; owner = []                                                                  # the trousers' own faces, seen from the towel
    for a, b, c in m.triangles(pants):
        q = [((v.position[0] * across[0] + (v.position[2] - CENTRE_Z) * across[2]), v.position[1], (v.position[0] * ahead[0] + (v.position[2] - CENTRE_Z) * ahead[2])) for v in (a, b, c)]
        if max(p[2] for p in q) > 4: tri.append(q); owner.append((a, b, c))
    def surface(s, y):
        best = -1e9
        for a, b, c in tri:
            if s < min(a[0], b[0], c[0]) or s > max(a[0], b[0], c[0]) or y < min(a[1], b[1], c[1]) or y > max(a[1], b[1], c[1]): continue
            det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(det) < 1e-9: continue
            i = ((b[1] - c[1]) * (s - c[0]) + (c[0] - b[0]) * (y - c[1])) / det; j = ((c[1] - a[1]) * (s - c[0]) + (a[0] - c[0]) * (y - c[1])) / det
            if i >= -1e-6 and j >= -1e-6 and i + j <= 1 + 1e-6: best = max(best, i * a[2] + j * b[2] + (1 - i - j) * c[2])
        return best
    ids = m.palette(pants); where = (len(m.streams) == 2, 16 if attr else 24)
    def bones(v):
        z = v.streams[attr]; o = where[1]; got = {}
        for k in range(4):
            if z[o + 4 + k]: got[ids[z[o + k] // 3]] = got.get(ids[z[o + k] // 3], 0) + z[o + 4 + k] / 255.
        return got
    def under(s, y):                                                                      # the trousers' point there: place, way out, bones
        best = None
        for (a, b, c), v in zip(tri, owner):
            if s < min(a[0], b[0], c[0]) or s > max(a[0], b[0], c[0]) or y < min(a[1], b[1], c[1]) or y > max(a[1], b[1], c[1]): continue
            det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(det) < 1e-9: continue
            i = ((b[1] - c[1]) * (s - c[0]) + (c[0] - b[0]) * (y - c[1])) / det; j = ((c[1] - a[1]) * (s - c[0]) + (a[0] - c[0]) * (y - c[1])) / det; k = 1 - i - j
            if min(i, j, k) < -1e-6: continue
            out_ = i * a[2] + j * b[2] + k * c[2]
            if best is None or out_ > best[0]: best = (out_, v, (i, j, k))
        if best is None: return None
        _, v, w = best; p = [sum(w[q] * v[q].position[x] for q in range(3)) for x in range(3)]; n = B.unit(B.cross(B.sub(v[1].position, v[0].position), B.sub(v[2].position, v[0].position)))
        if B.dot(n, ahead) < 0: n = B.mul(n, -1)
        mix = {}
        for q in range(3):
            for b_, x in bones(v[q]).items(): mix[b_] = mix.get(b_, 0) + w[q] * x
        four = sorted(mix.items(), key=lambda t: -t[1])[:4]; tot = sum(x for _, x in four); four = [(b_, x / tot) for b_, x in four] + [(0, 0.)] * (4 - len(four))
        return p + list(n) + [x for t in four for x in t]
    bend = 1 / 34.0                                                                    # how far the folded towel follows the body's roundness
    steps = 24; rest = []
    for n in range(steps + 1):
        y = min(top_y - length * 1.03 * n / steps, top_y - .3)
        need = max(surface(s, y) + s * s * bend for s in (-5.6, -3.8, -1.9, 0, 1.9, 3.8, 5.6))
        if need < 0: need = rest[-1] - .2 if rest else 12.
        if rest: need = max(need, rest[-1] - .10 * length / steps)              # it hangs: it does not follow the leg back in
        rest.append(need)
    smooth = [max(rest[n], sum(rest[max(0, n - 2):n + 3]) / len(rest[max(0, n - 2):n + 3])) for n in range(steps + 1)]
    def lie(t):
        f = max(0., min(steps - 1e-6, t / 1.03 * steps)); k = int(f); return smooth[k] + (smooth[k + 1] - smooth[k]) * (f - k)
    rows, uv, tris, nt = sheets(length, len(m.joints) == 92)
    pos = []; near = []
    for t, s, o in rows:
        depth = lie(t) - s * s * bend + .30 + o; y = top_y - t * length
        tuck = max(0., 1 - t / .085); depth -= tuck * (2.1 + max(0., o)); s = s * (1 - .10 * tuck)          # the top end goes in behind the waistband
        pos.append(tuple(s * across[k] + depth * ahead[k] + (0, y, CENTRE_Z)[k] for k in range(3)))
        near.append(min(flat, key=lambda f: (f[0] - s) ** 2 + (f[1] - y) ** 2)[3])
    chain = []
    for k in range(PLACES):
        q = [(math.exp(-((r[0] - k / (PLACES - 1)) / .05) ** 2), p) for r, p in zip(rows, pos)]; n = sum(a for a, _ in q); chain.append([sum(a * p[j] for a, p in q) / n for j in range(3)])
    CHAIN[(len(m.joints), place)] = chain + [list(across)]
    cloth = []
    for k in range(PLACES):
        y = top_y - .4 - length * k / (PLACES - 1); got = None
        while got is None: got = under(0., y); y += .7
        cloth.append(got)
    CLOTH[(len(m.joints), place)] = cloth
    N = [[0., 0., 0.] for _ in pos]; volume = 0.
    for a, b, c in tris:
        n = B.cross(B.sub(pos[b], pos[a]), B.sub(pos[c], pos[a])); volume += B.dot(pos[a], B.cross(pos[b], pos[c]))
        for i in (a, b, c):
            for k in range(3): N[i][k] += n[k]
    outward = volume > 0; verts = []
    for p, n, v0, q, row in zip(pos, N, near, uv, rows):
        n = B.unit(tuple(n)) if B.length(tuple(n)) > 1e-9 else ahead
        if not outward: n = B.mul(n, -1)
        v = m.move(v0, p); s = [bytearray(x) for x in v.streams]
        t = B.sub((0, -1, 0), B.mul(n, -n[1])); t = B.unit(t) if B.length(t) > .05 else across
        struct.pack_into('>4h', s[attr], base, *[round(x * 32767) for x in n], round(q[0] * 16384)); struct.pack_into('>4h', s[attr], base + 8, *[round(x * 32767) for x in t], round(q[1] * 16384))
        f = max(0., min(PLACES - 1., row[0] * (PLACES - 1))); k = min(PLACES - 2, int(f)); f -= k; b = round((f * f * (3 - 2 * f) * .5 + f * .5) * 255)
        s[attr][base + 16:base + 24] = bytes([0, 0, k * 3, k * 3 + 3, 0, 0, 255 - b, b])
        verts.append(B.Vertex(p, tuple(bytes(x) for x in s)))
    flip = not outward; start = out.vertex_base(); idx = []
    for a, b, c in tris:
        if flip: b, c = c, b
        if idx: idx.append(0xFFFF)
        idx += [start + a, start + b, start + c]
    at = out.add_indices(idx); out.vertices.extend(verts); r = list(d); r[1], r[2], r[3], r[5], r[6] = at, len(idx), len(idx) - 2, start, len(verts)
    out.add_part(NAMES[place + 3 * team], r, m.material(PANTS), pants, dict(triangles=len(tris), turf=True))
