"""Roster v41 (Nov 7): v40 + crash fix for loading a Season game.
Found in the recompiled code (sub_84A7B200): when a game loads, the game gathers each team's "star" players
(player tier, byte 18 bits 1-2, non-zero) into a fixed list with room for 13. The original game has 10-11 per team.
Moving real players into legend records (v27/v35) left the Steelers and Giants with 14 -> list overflow -> crash.
Fix: at most 11 stars per team; the lowest-rated extras keep their tier's low bit only (no longer a star).
usage: python make_roster_v41_star_cap.py <v40.ROS> <out.ROS>"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise'))
from ros_players_v1 import Roster, POS
import prime_time_franchise_v3 as FR
src, out = sys.argv[1:3]
R = Roster(open(src, 'rb').read()); FRR = FR.RosterFile.__new__(FR.RosterFile)
FRR.d = R.d; FRR.p0 = R.p0; FRR.t0 = R.t0; FRR.np = R.np
CAP = 11
for t in list(range(24)) + list(range(32, 40)):
    stars = [i for i in R.team_players(t) if (R.d[R.rec(i) + 18] >> 1) & 3]
    if len(stars) <= CAP: continue
    stars.sort(key=lambda i: -FR.overall(FRR.player(i)))
    for i in stars[CAP:]:
        R.d[R.rec(i) + 18] &= ~0x06 & 0xFF
        print(R.team_name(t), 'no longer a star:', R.name(i).strip(), POS[R.pos(i)])
mx = max(sum(1 for i in R.team_players(t) if (R.d[R.rec(i) + 18] >> 1) & 3) for t in list(range(24)) + list(range(32, 40)))
open(out, 'wb').write(R.d); print('max stars per team now', mx)
