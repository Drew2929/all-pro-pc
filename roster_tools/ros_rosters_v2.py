"""Build NFL rosters into APF 2K8 Roster.ROS (v2).
Each of the 24 league teams has 42 player slots (team record +39..+203, self-relative pointers).
Slot position code at player +170. Jersey number = top 7 bits of player +153.
Depth files: depth/<CODE>.txt lines POS|num|First|Last (ourlads, Nov 2026).
Players keep the slot's existing ratings/appearance (ratings not decoded yet).
usage: python ros_rosters_v1.py <in.ros> <out.ros>
"""
import struct, sys, os
from ros_names_v1 import Writer, SLACK_START, SLACK_END


class AppendWriter(Writer):
    """Writer that continues after strings already added by an earlier tool run."""
    def __init__(self, d):
        self.d, self.cache = d, {}
        end = SLACK_END
        while end > SLACK_START and d[end - 1] == 0:
            end -= 1
        self.pos = SLACK_START if end == SLACK_START else (end + 2 + 3) & ~1  # keep terminator, stay even

BASE, SZ = 882, 332
TEAM_BASE, TEAM_SIZE = 753745, 384
POS = {0: 'QB', 1: 'K', 2: 'P', 3: 'WR', 4: 'CB', 5: 'FS', 6: 'SS', 7: 'HB', 8: 'FB', 9: 'TE',
       10: 'OLB', 11: 'MLB', 12: 'C', 13: 'G', 14: 'T', 15: 'DT', 16: 'DE'}
TEAM_CODES = ['PHI', 'NYJ', 'CHI', 'CAR', 'DEN', 'MIA', 'WAS', 'DET', 'DAL', 'GB', 'PIT', 'NYG',
              'LAR', 'NE', 'CLE', 'KC', 'LV', 'HOU', 'SEA', 'ARI', 'SF', 'TB', 'ATL', 'MIN']
FALLBACK = {'FB': ['HB', 'TE'], 'HB': ['FB'], 'WR': ['TE'], 'TE': ['WR'], 'T': ['G'], 'G': ['T', 'C'],
            'C': ['G'], 'DE': ['OLB', 'DT'], 'DT': ['DE'], 'OLB': ['DE', 'MLB'], 'MLB': ['OLB'],
            'CB': ['FS', 'SS'], 'FS': ['SS', 'CB'], 'SS': ['FS', 'CB'], 'QB': [], 'K': ['P'], 'P': ['K']}


def slots(d, t):
    b = TEAM_BASE + TEAM_SIZE * t
    return [(b + k + struct.unpack('>i', d[b + k:b + k + 4])[0] - 1 - BASE) // SZ for k in range(39, 207, 4)]


def load_depth(path):
    by = {}
    for line in open(path, encoding='utf-8'):
        parts = line.strip().split('|')
        if len(parts) != 4 or parts[0] not in FALLBACK:
            continue
        pos, num, first, last = parts
        by.setdefault(pos, []).append((int(num) if num.isdigit() else None, first.strip(), last.strip()))
    return by


def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    w = AppendWriter(d)
    report = []
    for t, code in enumerate(TEAM_CODES):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'depth', code + '.txt')
        if not os.path.exists(path):
            report.append(f'{code}: no depth file, left as is')
            continue
        depth = load_depth(path)
        used = set()
        filled = kept = 0
        for p in slots(d, t):
            if p < 0 or p >= 2251:  # empty slot (points outside the player table)
                kept += 1
                continue
            rb = BASE + p * SZ
            pos = POS.get(d[rb + 170])
            pick = None
            for src in [pos] + FALLBACK.get(pos, []):
                for pl in depth.get(src, []):
                    if (pl[1], pl[2]) not in used:
                        pick = pl
                        break
                if pick:
                    break
            if not pick:  # last resort: any unused player on this team's depth chart
                for src in ('HB', 'TE', 'WR', 'G', 'T', 'DE', 'OLB', 'CB', 'SS', 'FS', 'MLB', 'DT'):
                    for pl in depth.get(src, []):
                        if (pl[1], pl[2]) not in used:
                            pick = pl
                            break
                    if pick:
                        break
            if not pick:
                kept += 1
                continue
            used.add((pick[1], pick[2]))
            num, first, last = pick
            w.point(rb + 122, first)
            w.point(rb + 118, last)
            if num is not None and 0 <= num <= 99:
                d[rb + 153] = (num << 1) | (d[rb + 153] & 1)
            filled += 1
        report.append(f'{code}: {filled} players set, {kept} slots kept')
    open(sys.argv[2], 'wb').write(d)
    print('\n'.join(report))
    print('wrote', sys.argv[2], 'string bytes', w.pos - 0x230300)


if __name__ == '__main__':
    main()
