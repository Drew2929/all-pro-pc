"""Fill the 8 user-team slots (32..39) with NFL teams (v2).
Base file must be one the game saved AFTER creating 8 teams (so each slot has a real 42-man roster).
Team record fields used: +207 name ptr, +211/+271 city code ptrs, +327..+332 six palette bytes (colours),
+258 logo id. Players: same as ros_rosters_v2 (names, jersey number).
usage: python ros_userteams_v1.py <in.ros> <out.ros>
"""
import sys, os
import ros_rosters_v2 as R
from ros_names_v1 import rd_str, target

# slot -> (team name, code, stadium, description, depth file)
USER = {
    32: ('Bills', 'BUF', 'Highmark Stadium', 'Home of the Buffalo Bills.', 'BUF'),
    33: ('Ravens', 'BAL', 'M&T Bank Stadium', 'Home of the Baltimore Ravens.', 'BAL'),
    34: ('Bengals', 'CIN', 'Paycor Stadium', 'Home of the Cincinnati Bengals.', 'CIN'),
    35: ('Colts', 'IND', 'Lucas Oil Stadium', 'Home of the Indianapolis Colts.', 'IND'),
    36: ('Jaguars', 'JAX', 'EverBank Stadium', 'Home of the Jacksonville Jaguars.', 'JAX'),
    37: ('Titans', 'TEN', 'Nissan Stadium', 'Home of the Tennessee Titans.', 'TEN'),
    38: ('Chargers', 'LAC', 'SoFi Stadium', 'Home of the Los Angeles Chargers.', 'LAC'),
    39: ('Saints', 'NO', 'Caesars Superdome', 'Home of the New Orleans Saints.', 'NO'),
}
# palette bytes per team, filled in once the palette numbering is known (None = leave as created)
COLORS = {}


def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    w = R.AppendWriter(d)
    here = os.path.dirname(os.path.abspath(__file__))
    for t, (name, code, stad, desc, df) in USER.items():
        tb = R.TEAM_BASE + R.TEAM_SIZE * t
        print(t, rd_str(d, target(d, tb + 207)), '->', name)
        w.point(tb + 207, name); w.point(tb + 211, code); w.point(tb + 271, code)
        # no stadium records exist for user slots (table has 25 entries); they use the generic stadium
        if t in COLORS:
            d[tb + 327:tb + 333] = bytes(COLORS[t])
        path = os.path.join(here, 'depth', df + '.txt')
        if not os.path.exists(path):
            print('   no depth file', df); continue
        depth = R.load_depth(path); used = set(); n = 0
        for p in R.slots(d, t):
            if p < 0 or p >= 2251: continue
            rb = R.BASE + p * R.SZ; pos = R.POS.get(d[rb + 170]); pick = None
            for src in [pos] + R.FALLBACK.get(pos, []):
                for pl in depth.get(src, []):
                    if (pl[1], pl[2]) not in used: pick = pl; break
                if pick: break
            if not pick: continue
            used.add((pick[1], pick[2])); num, f, l = pick
            w.point(rb + 122, f); w.point(rb + 118, l)
            if num is not None and 0 <= num <= 99:
                d[rb + 153] = (num << 1) | (d[rb + 153] & 1)
            n += 1
        print('   players set', n)
    open(sys.argv[2], 'wb').write(d)
    print('wrote', sys.argv[2], 'string bytes', w.pos - 0x230300)


if __name__ == '__main__':
    main()
