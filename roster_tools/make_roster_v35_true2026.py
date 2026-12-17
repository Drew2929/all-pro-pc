"""Roster v35 (Nov 6): TRUE 2026 pre-season rosters for all 32 teams from the SOFTDRINK 2K28 data, injuries ignored.
For every team the 53-man roster is cut to the game's 42 slots by depth-chart rank (starters first, then backups by
how good they are; a kicker, a punter and two QBs are always kept). Players already in the game keep their record
(face/head untouched) and get their 2026 ratings, years in the league, jersey number, height and weight re-applied.
Players who were missing (e.g. Lamar Jackson, Jalen Hurts, Pat Surtain - dropped earlier because the Nov-2026 depth
charts had them injured) take over the record of a cut player with the same skin tone and closest build: name,
position, number, years, ratings, height, weight are written; the record's head and every unmapped byte stay.
Legend bio strings on new records are blanked (college kept). Uniforms, palettes, team data untouched.
usage: python make_roster_v35_true2026.py <v34.ROS> <softdrink.json> <out.ROS> <report.txt>"""
import os, sys, json, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise'))
from ros_players_v1 import Roster, POS, F, rel, text, PS, set_bits
from match_sd_v1 import build, match, norm
from ros_names_v1 import SLACK_START, SLACK_END

MAP = dict(spd='speed', agl='agility', pst='pass_arm_strength', stm='stamina', kpw='kick_power', dur='durability',
           str='strength', jmp='jumping', cvr='coverage', rrt='run_route', tkl='tackle', btk='break_tackle',
           pac='pass_accuracy', prc='pass_read_coverage', cat='catch', rbk='run_blocking', pbk='pass_blocking',
           sec='hold_onto_ball', prs='pass_rush', rco='run_coverage', kac='kick_accuracy', com='composure',
           scr='scramble', agg='aggressiveness')
F['weight'] = [(23, 4, 4, 0), (22, 0, 5, 4)]
SLOT = {0: 'PHI', 1: 'NYJ', 2: 'CHI', 3: 'CAR', 4: 'DEN', 5: 'MIA', 6: 'WAS', 7: 'DET', 8: 'DAL', 9: 'GB',
        10: 'PIT', 11: 'NYG', 12: 'LAR', 13: 'NE', 14: 'CLE', 15: 'KC', 16: 'LV', 17: 'HOU', 18: 'SEA',
        19: 'ARI', 20: 'SF', 21: 'TB', 22: 'ATL', 23: 'MIN', 32: 'BUF', 33: 'BAL', 34: 'CIN', 35: 'IND',
        36: 'JAX', 37: 'TEN', 38: 'LAC', 39: 'NO'}
GRP = dict(QB='QB', K='K', P='K', WR='SK', CB='SK', FS='SK', SS='SK', HB='SK', FB='BIG', TE='BIG', OLB='LB',
           ILB='LB', C='OL', G='OL', T='OL', DT='DL', DE='DL')
STR_BIO = list(range(0x118, 0x14C, 4))


class StrWriter:
    def __init__(self, d):
        self.d = d; self.cache = {}
        end = SLACK_END
        while end > SLACK_START and d[end - 1] == 0: end -= 1
        self.pos = SLACK_START if end == SLACK_START else (end + 2 + 3) & ~1
    def put(self, s):
        if s in self.cache: return self.cache[s]
        raw = s.encode('utf-16-be') + b'\0\0'
        if self.pos + len(raw) > SLACK_END: raise RuntimeError('out of string space')
        o = self.pos; self.d[o:o + len(raw)] = raw; self.pos += len(raw); self.cache[s] = o; return o
    def point(self, field, s):
        o = self.put(s); struct.pack_into('>i', self.d, field, o - field + 1)


def importance(p):
    r = p['ratings']; pos = p['position']
    if pos == 'QB': return r['pass_accuracy'] + r['pass_read_coverage'] + r['pass_arm_strength']
    if pos in ('K', 'P'): return r['kick_power'] + r['kick_accuracy']
    if pos in ('HB', 'FB'): return r['speed'] + r['break_tackle'] + r['agility']
    if pos in ('WR', 'TE'): return r['catch'] + r['run_route'] + r['speed']
    if pos in ('C', 'G', 'T'): return r['run_blocking'] + r['pass_blocking'] + r['strength']
    if pos in ('DT', 'DE'): return r['pass_rush'] + r['tackle'] + r['strength']
    if pos in ('OLB', 'ILB'): return r['tackle'] + r['run_coverage'] + r['coverage']
    return r['coverage'] + r['speed'] + r['tackle']


def pick42(players):
    order = sorted(players, key=lambda p: (p['depth']['rank'], -importance(p)))
    chosen = order[:42]
    # always a K, a P and two QBs
    for pos, need in (('K', 1), ('P', 1), ('QB', 2)):
        have = [p for p in chosen if p['position'] == pos]
        extra = [p for p in order[42:] if p['position'] == pos]
        while len(have) < need and extra:
            drop = next(p for p in reversed(chosen) if p['position'] not in ('K', 'P', 'QB'))
            chosen.remove(drop); x = extra.pop(0); chosen.append(x); have.append(x)
    return chosen


def apply_player(R, i, p):
    a = R.rec(i)
    for k, sk in MAP.items(): R.set_rating(i, k, p['ratings'][sk])
    R.set_field(i, 'years_pro', max(0, min(31, int(p.get('years_pro', 0)))))
    R.set_field(i, 'jersey', max(0, min(99, int(p.get('jersey', 0)))))
    h = int(p.get('height_in', 0)); w = int(p.get('weight_lb', 0))
    if 60 <= h <= 84: R.d[a + 217] = h
    if 150 <= w <= 400: R.set_field(i, 'weight', w)


src, sdp, out, rep = sys.argv[1:5]
R = Roster(open(src, 'rb').read()); sd = json.load(open(sdp)); full, last = build(sd)
W = StrWriter(R.d)
P = sd['players']; teams = {t['abbreviation']: t for t in sd['teams']}
lines = []; tot_new = tot_kept = 0; skin_off = 0
def skin_of(p): return 5 - (int(p['appearance']['skin']) & 7)
# pass 1: per team, who stays / who is missing / which records + pointer fields are free
plan = {}
pool = []            # free records league-wide (their heads can go to any team: pointers get redirected)
for slot, ab in SLOT.items():
    tb = R.t0 + slot * 0x180
    fields = [tb + 4 * s for s in range(R.d[tb + 0xC5])]
    recs = [(rel(R.d, f) - R.p0) // PS for f in fields]
    sel = pick42([P[k] for k in teams[ab]['players']])
    sel_ids = {p['_id'] for p in sel}
    kept = {}
    for i in recs:
        k, _ = match(R.name(i), POS[R.pos(i)] if R.pos(i) < 17 else '?', sd, full, last)
        if k is not None and k in sel_ids and k not in {q['_id'] for q in kept.values()}: kept[i] = P[k]
    free_fields = [f for f, i in zip(fields, recs) if i not in kept]
    cut = [i for i in recs if i not in kept]
    missing = [p for p in sel if p['_id'] not in {q['_id'] for q in kept.values()}]
    assert len(missing) == len(free_fields) == len(cut), (ab, len(missing), len(free_fields))
    plan[ab] = dict(kept=kept, free_fields=free_fields, missing=missing, cut=cut)
    pool += cut
    for i in cut: lines.append(f"{ab}: - {R.name(i).strip()} ({POS[R.pos(i)] if R.pos(i) < 17 else '?'}) not on the 2026 roster")
# pass 2: every missing player takes the free record (any team) with the same skin tone and the closest build
free = set(pool); assign = {}
allmiss = [(ab, p) for ab in plan for p in plan[ab]['missing']]
allmiss.sort(key=lambda x: (x[1]['depth']['rank'], -importance(x[1])))
for ab, p in allmiss:
    sk = skin_of(p); grp = GRP[p['position']]; h = int(p.get('height_in', 72)); w = int(p.get('weight_lb', 220))
    r = min(free, key=lambda r: (abs(R.field(r, 'skin') - sk) * 1000 +
                                 (0 if GRP.get(POS[R.pos(r)] if R.pos(r) < 17 else 'SK', 'SK') == grp else 15) +
                                 abs(R.d[R.rec(r) + 217] - h) * 3 + abs(R.field(r, 'weight') - w) * 0.4))
    free.discard(r); assign[p['_id']] = r
    if R.field(r, 'skin') != sk: skin_off += 1
# pass 3: write
for ab, pl in plan.items():
    for i, p in pl['kept'].items(): apply_player(R, i, p)
    for f, p in zip(pl['free_fields'], pl['missing']):
        r = assign[p['_id']]; a = R.rec(r); old = R.name(r).strip()
        W.point(a + 0, p['last']); W.point(a + 4, p['first'])
        for so in STR_BIO: W.point(a + so, p.get('college', '') if so == 0x11C else '')
        R.d[a + 52] = POS.index(p['position'])
        apply_player(R, r, p)
        struct.pack_into('>i', R.d, f, a - f + 1)          # the team's free pointer now points at this record
        lines.append(f"{ab}: + {p['first']} {p['last']} {p['position']} #{p['jersey']} (depth {p['depth']['rank']}, "
                     f"skin {skin_of(p)}) in the record of {old} (skin {R.field(r, 'skin')})")
    tot_new += len(pl['missing']); tot_kept += len(pl['kept'])
    lines.append(f"{ab}: {len(pl['kept'])} kept, {len(pl['missing'])} added")
# verify: every record used once, 42 per team
cnt = collections.Counter()
for slot in SLOT:
    tp = R.team_players(slot); assert len(tp) == 42, slot
    for i in tp: cnt[i] += 1
assert all(v == 1 for v in cnt.values())
open(out, 'wb').write(R.d); open(rep, 'w').write('\n'.join(lines) + '\n')
print('kept', tot_kept, 'added', tot_new, 'skin tone off', skin_off, 'string bytes used', W.pos - SLACK_START)
