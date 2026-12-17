"""Roster v43 (Nov 9): every player gets his REAL skin tone back.
v27/v42 put players into records chosen by position first, so 535 players ended up with the skin tone of the
record's old owner. Skin is its own setting (v19 wrote it directly with no problems), so only that field changes.
Real skin = the value v19 wrote from the 2026 player data, matched by name. Heads, face shapes and every other
byte stay exactly as they are.
usage: python make_roster_v43_skin.py <in.ROS> <Roster_nfl_32_v19_skin.ROS> <out.ROS> [report.txt]"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'franchise'))
from ros_players_v1 import Roster
src, ref, out = sys.argv[1:4]; rep = sys.argv[4] if len(sys.argv) > 4 else None
A = Roster(open(ref, 'rb').read()); B = Roster(open(src, 'rb').read())
TEAMS = list(range(24)) + list(range(32, 40))
real = collections.defaultdict(set)
for t in TEAMS:
    for i in A.team_players(t): real[A.name(i)].add(A.field(i, 'skin'))
fixed, lines = 0, []
for t in TEAMS:
    for i in B.team_players(t):
        s = real.get(B.name(i))
        if not s or len(s) != 1: continue
        want = next(iter(s)); have = B.field(i, 'skin')
        if want != have:
            B.set_field(i, 'skin', want); fixed += 1
            lines.append(f'{B.name(i):28s} skin {have} -> {want}')
open(out, 'wb').write(B.d)
print('skin tone fixed for', fixed, 'players')
if rep: open(rep, 'w').write('\n'.join(lines) + '\n')
