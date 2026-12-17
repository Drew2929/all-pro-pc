"""Write NFL colours into Roster.ROS colour table (v1).
Colour table: 48-byte entries found by signature 01 03 02 04 00 09 00 00 ff at +11. Entry = 3 logo colours (RGB at
+0,+4,+8) | 9 id bytes | 7 colours (RGB at +20+4k): [silver, black, c1, c2, c3, c4, c5].
Mapping (from in-game diffs): league team t -> entries 1+2t (home), 2+2t (away); user slot 32+k -> 61+2k, 62+2k.
usage: python ros_colors_v1.py <in.ros> <out.ros>
"""
import json, re, sys, os
TEAMS = ['PHI','NYJ','CHI','CAR','DEN','MIA','WAS','DET','DAL','GB','PIT','NYG','LAR','NE','CLE','KC','LV','HOU','SEA','ARI','SF','TB','ATL','MIN']
USER = ['BUF','BAL','CIN','IND','JAX','TEN','LAC','NO']


def rgb(h):
    return bytes.fromhex(h)


def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    cols = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logos', 'nfl_colors_v1.json')))
    sig = bytes.fromhex('0103020400090000ff')
    pos = [m.start() - 11 for m in re.finditer(re.escape(sig), bytes(d))]
    print('entries', len(pos))

    def write(entry, logo, uni):
        p = pos[entry]
        for k, c in enumerate(logo):
            d[p + 4 * k:p + 4 * k + 3] = rgb(c)
        for k, c in enumerate(uni):
            o = p + 20 + 4 * (2 + k)
            d[o:o + 3] = rgb(c)

    for t, code in enumerate(TEAMS):
        c = cols[code]
        write(1 + 2 * t, c['logo'], c['home']); write(2 + 2 * t, c['logo'], c['away'])
    for k, code in enumerate(USER):
        c = cols[code]
        write(61 + 2 * k, c['logo'], c['home']); write(62 + 2 * k, c['logo'], c['away'])
    open(sys.argv[2], 'wb').write(d)
    print('wrote', sys.argv[2])


if __name__ == '__main__':
    main()
