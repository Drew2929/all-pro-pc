"""Set NFL uniform palettes, helmet shell colour and crest routing for all 32 teams (v1).
Uses ros_palette_v1 pointer chain. Per team (HOME and AWAY bank):
  palette[2..6] = [jersey, colour2, colour3, pants, helmet]   (from nfl_colors_v1.json)
  palette[7], palette[8] (and [9] if needed) = logo colours that are not white/black
  helmet selector byte1 = 6 (shell = helmet colour)
  crest selector = [crest#, 00(bg = palette0 silver), a, b, c, 00, 00, 00]
     a/b/c = palette index for logo mask R/G/B; layer-2 routed to silver so stray detail art vanishes.
Writes logo_routes_v1.json: code -> [a, b, c] colours actually used (for the mask builder).
usage: python ros_appearance_v1.py <in.ros> <out.ros>
"""
import json, os, struct, sys
import ros_palette_v1 as P

TEAMS = ['PHI', 'NYJ', 'CHI', 'CAR', 'DEN', 'MIA', 'WAS', 'DET', 'DAL', 'GB', 'PIT', 'NYG', 'LAR', 'NE', 'CLE',
         'KC', 'LV', 'HOU', 'SEA', 'ARI', 'SF', 'TB', 'ATL', 'MIN']
USER = ['BUF', 'BAL', 'CIN', 'IND', 'JAX', 'TEN', 'LAC', 'NO']
HERE = os.path.dirname(os.path.abspath(__file__))


def rgb(h):
    return int(h, 16)


def is_white(h):
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return min(r, g, b) > 200


def is_black(h):
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return max(r, g, b) < 40


def put(d, off, idx, h):
    d[off + 4 * idx:off + 4 * idx + 4] = struct.pack('>I', 0xFF000000 | rgb(h))


def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    cols = json.load(open(os.path.join(HERE, '..', 'logos', 'nfl_colors_v1.json')))
    routes = {}
    for slot, code in list(enumerate(TEAMS)) + [(32 + k, c) for k, c in enumerate(USER)]:
        info = P.team_info(bytes(d), slot)
        c = cols[code]
        # logo colours -> palette indices
        free = [7, 8, 9]
        logo_idx, logo_cols = [], []
        for h in c['logo']:
            if is_white(h):
                logo_idx.append(0); logo_cols.append('C0C0C0')
            elif is_black(h):
                logo_idx.append(1); logo_cols.append('101010')
            else:
                logo_idx.append(free.pop(0)); logo_cols.append(h)
        for bank, key in ((info['home'], 'home'), (info['away'], 'away')):
            for k, h in enumerate(c[key]):
                put(d, bank, 2 + k, h)
            for i, h in zip(logo_idx, logo_cols):
                if i >= 7:
                    put(d, bank, i, h)
        for sel in (info['home_helmet'], info['away_helmet']):
            d[sel + 1] = 6
        for sel in (info['home_crest'], info['away_crest']):
            d[sel + 1:sel + 8] = bytes([0] + logo_idx + [0, 0, 0])
        routes[code] = logo_cols
        print(slot, code, 'logo idx', logo_idx, logo_cols)
    open(sys.argv[2], 'wb').write(d)
    json.dump(routes, open(os.path.join(HERE, '..', 'logos', 'logo_routes_v1.json'), 'w'), indent=1)
    print('wrote', sys.argv[2])


if __name__ == '__main__':
    main()
