"""Roster v22 (Nov 6): v21 + real years-in-league for the 32 NFL teams' players matched to SOFTDRINK 2K28
(the old values came from the original APF legends, e.g. Cam Ward showed 18 years). Used by the franchise for age.
usage: python make_roster_v22_years.py <v21.ROS> <softdrink.json> <out.ROS>"""
import sys, json
from ros_players_v1 import Roster, POS
from match_sd_v1 import build, match
src, sdp, out = sys.argv[1:4]
R = Roster(open(src, 'rb').read()); sd = json.load(open(sdp)); full, last = build(sd)
n = 0
for t in list(range(24)) + list(range(32, 40)):
    for i in R.team_players(t):
        k, _ = match(R.name(i), POS[R.pos(i)], sd, full, last)
        if k is None: continue
        R.set_field(i, 'years_pro', max(0, min(31, int(sd['players'][k].get('years_pro', 0))))); n += 1
open(out, 'wb').write(R.d); print('years pro set for', n)
