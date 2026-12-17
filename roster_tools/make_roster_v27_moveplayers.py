"""Roster v27 (Nov 6): keep every legend head 100% intact - move the PLAYERS instead.
v23-v26 tried to move head data between records and twisted the heads (part of the head lives in bytes the
Mod Studio hasn't mapped). v27 never touches those bytes. Each real 2026 player is assigned the record
(slot) of an original APF legend whose skin tone matches his real one (then closest build), and only the
fields the Mod Studio has mapped as NOT appearance/equipment are written into that record: name and all text
pointers, position, jersey number, years pro, ratings, abilities, depth chart, tier. The legend's head,
skin, body, height, weight and every unmapped byte stay exactly as the game made them.
Team membership pointers are redirected to the new record. Logos/colours/uniforms untouched.
usage: python make_roster_v27_moveplayers.py <v22.ROS> <original Roster.ROS> <softdrink.json> <out.ROS> <report>"""
import os, sys, json, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise'))
from mod_editor.apf_studio import save_roster_players as S
from ros_players_v1 import Roster, POS, F, rel, PS, TS
from match_sd_v1 import build, match
F['weight'] = [(23, 4, 4, 0), (22, 0, 5, 4)]
KEEP_CATS = {'identity', 'ability', 'ability_style', 'base_rating', 'depth_chart', 'tier'}
MASK = bytearray(PS)
for f in S.FIELDS:
    if f.category in KEEP_CATS:
        for p in f.parts:
            MASK[p.byte_offset] |= (((1 << p.width) - 1) << p.storage_shift) & 0xFF
for o in range(186, 217): MASK[o] = 0xFF
STR = [0x0, 0x4] + list(range(0x118, 0x14C, 4))
GRP = dict(QB='QB', K='K', P='K', WR='SK', CB='SK', FS='SK', SS='SK', HB='SK', FB='BIG', TE='BIG', OLB='LB',
           ILB='LB', C='OL', G='OL', T='OL', DT='DL', DE='DL')
src, orig, sdp, out, rep = sys.argv[1:6]
V = Roster(open(src, 'rb').read()); O = Roster(open(orig, 'rb').read()); N = Roster(bytes(V.d))
sd = json.load(open(sdp)); full, last = build(sd)
slots = list(range(24)) + list(range(32, 40))
members = []  # (team slot, pointer field, record)
for t in slots:
    tb = V.t0 + t * TS
    for s in range(V.d[tb + 0xC5]):
        f = tb + 4 * s; members.append((t, f, (rel(V.d, f) - V.p0) // PS))
recs = [m[2] for m in members]; assert len(set(recs)) == len(recs)
ident = {}
for t, f, i in members:
    k, _ = match(V.name(i), POS[V.pos(i)], sd, full, last)
    x = sd['players'][k] if k is not None else None
    h = int(x['height_in']) if x and 60 <= int(x.get('height_in', 0)) <= 84 else V.d[V.rec(i) + 217]
    w = int(x['weight_lb']) if x and 150 <= int(x.get('weight_lb', 0)) <= 400 else V.field(i, 'weight')
    ident[i] = dict(skin=V.field(i, 'skin'), h=h, w=w, g=GRP[POS[V.pos(i)]], matched=k is not None)
head = {r: dict(skin=O.field(r, 'skin'), h=O.d[O.rec(r) + 217], w=O.field(r, 'weight'), g=GRP.get(POS[O.pos(r)], 'SK')
                if O.pos(r) < len(POS) else 'SK') for r in recs}
free = set(recs); assign = {}
# matched (real-tone) players first, rarest tones first, so they get true matches
order = sorted(recs, key=lambda i: (not ident[i]['matched'], sum(1 for r in recs if head[r]['skin'] == ident[i]['skin']),
                                    -ident[i]['w']))
for i in order:
    p = ident[i]
    r = min(free, key=lambda r: (abs(head[r]['skin'] - p['skin']) * 1000 + abs(head[r]['h'] - p['h']) * 3 +
                                 abs(head[r]['w'] - p['w']) * 0.4 + (0 if head[r]['g'] == p['g'] else 12)))
    free.discard(r); assign[i] = r
lines = []; off = 0
for t, f, i in members:
    r = assign[i]; a, b = V.rec(i), N.rec(r)
    for o in range(PS):
        m = MASK[o]
        if m: N.d[b + o] = (N.d[b + o] & ~m & 0xFF) | (V.d[a + o] & m)
    # rebuild the destination's identity from the SOURCE snapshot only (N.d[b] started as V's record r)
    for so in STR:
        tgt = rel(V.d, a + so)
        struct.pack_into('>i', N.d, b + so, tgt - (b + so) + 1)
    N.set_field(r, 'skin', head[r]['skin'])
    struct.pack_into('>i', N.d, f, b - f + 1)
    if head[r]['skin'] != ident[i]['skin']: off += 1
    lines.append(f"{V.name(i):26s} {POS[V.pos(i)]:3s} real skin {ident[i]['skin']} -> slot of {O.name(r)} "
                 f"(skin {head[r]['skin']}, {head[r]['h']}in {head[r]['w']}lb {POS[O.pos(r)] if O.pos(r) < 17 else '?'})")
open(out, 'wb').write(N.d); open(rep, 'w').write('\r\n'.join(sorted(lines)) + '\r\n')
# verify
chk = collections.Counter()
for t in slots:
    for i in N.team_players(t): chk[i] += 1
names_ok = sum(1 for t, f, i in members if N.name(assign[i]) == V.name(i))
print('players', len(members), 'records used once', all(v == 1 for v in chk.values()), 'names moved ok', names_ok,
      'skin off by tone', off)
print('\n'.join(l for l in lines if l.startswith(('Cam Ward', 'Josh Allen', 'Patrick Mahomes', 'Derrick Henry', 'Matthew Stafford'))))
