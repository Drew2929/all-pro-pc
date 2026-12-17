"""Roster v42 (Nov 7): in-game crash fix - every player goes back into a record of HIS OWN position.
The 2026 rosters (v27/v35) moved real players into legend records chosen for skin tone only, so 1,024 players sat in
records made for another position: kickers and punters in old cornerback/linebacker records, Nick Bosa in a kicker's
record, Malik Willis in a kicker's record... The game keeps position-specific data in parts of the record no tool has
mapped (kicking/throwing/animation sets); two real games crashed in the on-field player code 2-4 minutes in.
Now kickers, punters and QBs move into records that were ORIGINALLY kicker/punter/QB records, and every other player
into a record of his own position or its family (OL, DL, LB, DB, receivers/backs), chosen for skin tone first. Moved with the player: name and all text, position, number, years, ratings, abilities,
depth, tier, height, weight, equipment (sleeves capped at the values the original game uses). Heads stay with records.
Team membership is redirected. Also writes id_map.json (old record -> new record) for the franchise save.
usage: python make_roster_v42_position_records.py <in.ROS> <original Roster.ROS> <out.ROS> <id_map.json> <report.txt>"""
import os, sys, json, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise'))
from mod_editor.apf_studio import save_roster_players as S
from ros_players_v1 import Roster, POS, F, rel, PS

KEEP_CATS = {'identity', 'ability', 'ability_style', 'base_rating', 'depth_chart', 'tier', 'equipment'}
MASK = bytearray(PS)
for f in S.FIELDS:
    if f.category in KEEP_CATS:
        for p in f.parts:
            MASK[p.byte_offset] |= (((1 << p.width) - 1) << p.storage_shift) & 0xFF
for o in range(186, 217): MASK[o] = 0xFF
MASK[217] = 0xFF                                    # height
for off, sh, w, vs in [(23, 4, 4, 0), (22, 0, 5, 4)]:  # weight
    MASK[off] |= (((1 << w) - 1) << sh) & 0xFF
MASK[52] = 0xFF                                     # position
STR = [0x0, 0x4] + list(range(0x118, 0x14C, 4))
F.update(weight=[(23, 4, 4, 0), (22, 0, 5, 4)], sleeve=[(13, 2, 2, 0)])
FALLBACK = dict(C=['G', 'T'], FS=['SS', 'CB'], HB=['FB', 'WR'], SS=['FS', 'CB'], FB=['HB', 'TE'], G=['T', 'C'],
                T=['G'], TE=['FB', 'DE'], WR=['CB'], CB=['FS', 'SS'], OLB=['ILB', 'DE'], ILB=['OLB'], DE=['OLB', 'DT'],
                DT=['DE'], QB=[], K=['P'], P=['K'])

src, orig, out, mapf, rep = sys.argv[1:6]
V = Roster(open(src, 'rb').read()); O = Roster(open(orig, 'rb').read()); N = Roster(bytes(V.d))
slots = list(range(40))
members = []
for t in slots:
    tb = V.t0 + t * 0x180
    for s in range(V.d[tb + 0xC5]):
        f = tb + 4 * s; members.append((t, f, (rel(V.d, f) - V.p0) // PS))
recs = [m[2] for m in members]
opos = {r: (POS[O.pos(r)] if O.pos(r) < 17 else '?') for r in range(O.np)}
free = set(range(O.np))
def look(i): return dict(skin=V.field(i, 'skin'), h=V.d[V.rec(i) + 217], w=V.field(i, 'weight'))
order = sorted(members, key=lambda m: (0 if POS[V.pos(m[2])] in ('K', 'P') else 1 if POS[V.pos(m[2])] == 'QB' else 2,
                                       m[0] >= 24, m[0]))
assign = {}; fallback_used = collections.Counter(); skin_off = 0
for t, f, i in order:
    pos = POS[V.pos(i)]; L = look(i)
    FAM = dict(QB=['QB'], K=['K'], P=['P'], WR=['WR', 'CB'], HB=['HB', 'FB'], FB=['FB', 'HB', 'TE'], TE=['TE', 'FB'],
               C=['C', 'G', 'T'], G=['G', 'T', 'C'], T=['T', 'G', 'C'], DE=['DE', 'DT', 'OLB'], DT=['DT', 'DE'],
               OLB=['OLB', 'ILB', 'DE'], ILB=['ILB', 'OLB'], CB=['CB', 'FS', 'SS', 'WR'], FS=['FS', 'SS', 'CB'], SS=['SS', 'FS', 'CB'])
    fam = FAM.get(pos, [pos])
    cands = [r for r in free if opos[r] in fam]
    exact = [r for r in cands if opos[r] == pos]
    if not cands: cands = [r for r in free if opos[r] in FALLBACK.get(pos, [])] or list(free)
    want = pos
    r = min(cands, key=lambda r: (abs(O.field(r, 'skin') - L['skin']) * 1000 + (0 if opos[r] == pos else 40) +
                                  abs(O.d[O.rec(r) + 217] - L['h']) * 3 + abs(O.field(r, 'weight') - L['w']) * 0.4 +
                                  (0 if r == i else 1)))
    free.discard(r); assign[i] = r
    if opos[r] != pos: fallback_used[(pos, opos[r])] += 1
    if O.field(r, 'skin') != L['skin']: skin_off += 1
lines = []
for t, f, i in members:
    r = assign[i]; a, b = V.rec(i), N.rec(r)
    for o in range(PS):
        m = MASK[o]
        if m: N.d[b + o] = (N.d[b + o] & ~m & 0xFF) | (V.d[a + o] & m)
    for so in STR:
        tgt = rel(V.d, a + so); struct.pack_into('>i', N.d, b + so, tgt - (b + so) + 1)
    if N.field(r, 'sleeve') > 1: N.set_field(r, 'sleeve', 0)
    struct.pack_into('>i', N.d, f, b - f + 1)
    if r != i:
        lines.append(f"{V.team_name(t)[:12]:12s} {V.name(i).strip():26s} {POS[V.pos(i)]:3s} record {i} ({opos[i]}) -> {r} ({opos[r]})")
# verify
chk = collections.Counter(i for t in slots for i in N.team_players(t))
assert all(v == 1 for v in chk.values()) and len(chk) == len(members)
bad = [(N.team_name(t), N.name(i).strip(), POS[N.pos(i)], opos[i]) for t in range(40) for i in N.team_players(t)
       if POS[N.pos(i)] in ('K', 'P', 'QB') and opos[i] != POS[N.pos(i)]]
open(out, 'wb').write(N.d); json.dump({str(k): v for k, v in assign.items()}, open(mapf, 'w'))
open(rep, 'w').write('\n'.join(sorted(lines)) + '\n')
mis = sum(1 for t in slots for i in N.team_players(t) if POS[N.pos(i)] != opos[i])
print('players', len(members), 'moved', len(lines), 'still off-position', mis, 'fallbacks', dict(fallback_used),
      'K/P/QB not in own record', len(bad), 'skin off', skin_off)
