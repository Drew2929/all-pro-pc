"""Roster v21 (Nov 6): v20 + the real 2026 free-agent pool.
The 336 placeholder players on APF's unused online teams (slots 24-31, named '****************') become the best
336 of SOFTDRINK 2K28's 377 free agents: name (max 16 letters, the size of each placeholder's own name space),
position, jersey number, years pro, height, skin tone and base ratings. Nothing on the 32 NFL teams changes.
usage: python make_roster_v21_fa.py <v20.ROS> <softdrink.json> <out.ROS> <report.txt>"""
import sys, json, collections, struct
from ros_players_v1 import Roster, POS, rel, get_bits, set_bits, F
sys.path.insert(0, 'app')
from apf_franchise_v1 import W, RAT
MAP = dict(spd='speed', agl='agility', pst='pass_arm_strength', stm='stamina', kpw='kick_power', dur='durability',
           str='strength', jmp='jumping', cvr='coverage', rrt='run_route', tkl='tackle', btk='break_tackle',
           pac='pass_accuracy', prc='pass_read_coverage', cat='catch', rbk='run_blocking', pbk='pass_blocking',
           sec='hold_onto_ball', prs='pass_rush', rco='run_coverage', kac='kick_accuracy', com='composure',
           scr='scramble', agg='aggressiveness')
SDPOS = {'LB': 'OLB', 'OL': 'G', 'DL': 'DT', 'S': 'SS', 'RB': 'HB'}
src, sdp, out, rep = sys.argv[1:5]
R = Roster(open(src, 'rb').read()); sd = json.load(open(sdp))
def ovr(x, pos):
    w = W[pos]; return sum(x['ratings'].get(MAP[k], 0) * v for k, v in w.items())
pool = []
for k in sd['free_agents']:
    x = sd['players'][k]; pos = SDPOS.get(x['position'], x['position'])
    if pos in POS: pool.append((ovr(x, pos), pos, x))
pool.sort(key=lambda t: -t[0])
# most common player_type per position on the NFL teams (keeps the body model sensible)
pt = collections.defaultdict(collections.Counter)
nfl_slots = list(range(24)) + list(range(32, 40))
for s in nfl_slots:
    for i in R.team_players(s): pt[R.d[R.rec(i) + 52]][R.d[R.rec(i) + 54]] += 1
slots = [i for s in range(24, 32) for i in R.team_players(s)]
def write_name(field, text):
    p = rel(R.d, field)
    cap = 0
    while R.d[p + 2 * cap:p + 2 * cap + 2] != b'\0\0': cap += 1
    t = text[:cap]
    R.d[p:p + 2 * cap] = b'\0' * (2 * cap)
    R.d[p:p + 2 * len(t)] = t.encode('utf-16-be')
    return t
lines = []
for i, (o, pos, x) in zip(slots, pool):
    a = R.rec(i)
    last = write_name(a + 0, x['last']); first = write_name(a + 4, x['first'])
    code = POS.index(pos); R.d[a + 52] = code; R.d[a + 53] = code
    R.d[a + 54] = pt[code].most_common(1)[0][0]
    for k, b in MAP.items(): R.set_rating(i, k, x['ratings'].get(b, R.rating(i, k)))
    R.set_field(i, 'skin', max(0, min(5, 5 - (int(x['appearance']['skin']) & 7))))
    R.set_field(i, 'jersey', max(0, min(99, int(x.get('jersey', 0)))))
    R.set_field(i, 'years_pro', max(0, min(31, int(x.get('years_pro', 0)))))
    if 60 <= int(x.get('height_in', 0)) <= 84: R.d[a + 217] = int(x['height_in'])
    lines.append(f'{first} {last:18s} {pos:3s} ovr {o:5.1f}')
open(out, 'wb').write(R.d)
open(rep, 'w').write(f'{len(lines)} free agents written into slots 24-31\r\n' + '\r\n'.join(lines) + '\r\n')
print(len(lines), 'written; best:', lines[:5])
