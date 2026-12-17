"""Read/write APF 2K8 team uniform palettes in the save Roster.ROS (v1).
Layout (from the open-source APF 2K8 Mod Studio docs/code, MIT): ROST root at file offset 4.
Root table i: count at root+8i, self-relative pointer at root+8i+4 (target = field + value - 1).
Table 4 teams (0x180), 16 palettes (0x30: ten ARGB + 8 meta bytes), 17 selectors (8 bytes), 19 configs (0x98).
team+0xBC -> config; config+0x70 -> HOME palette, +0x74 -> AWAY palette; config + slot*4 -> HOME selector
slots (14 per bank), AWAY selectors start at config+56. Selector slot 3 = helmet (byte1 = shell palette index),
slot 5 = crest (byte0 = crest catalog index). Palette index 0 = white/silver, 1 = black, 2..9 = colours 1..8.
Crest shading: shell*(1-r-g) + palette[0]*red + palette[2]*green.
"""
import struct, sys, json

ROOT = 4


def u32(d, o): return struct.unpack('>I', d[o:o + 4])[0]
def s32(d, o): return struct.unpack('>i', d[o:o + 4])[0]
def rel(d, field): return field + s32(d, field) - 1


def table(d, i):
    return u32(d, ROOT + 8 * i), rel(d, ROOT + 8 * i + 4)


def team_info(d, t):
    _, teams = table(d, 4)
    tb = teams + 0x180 * t
    cfg = rel(d, tb + 0xBC)
    home = rel(d, cfg + 0x70); away = rel(d, cfg + 0x74)
    sel = lambda bank, slot: rel(d, cfg + bank * 56 + slot * 4)
    return dict(team=tb, config=cfg, home=home, away=away,
                home_helmet=sel(0, 3), home_crest=sel(0, 5), away_helmet=sel(1, 3), away_crest=sel(1, 5))


def palette(d, off): return [u32(d, off + 4 * k) for k in range(10)]


def dump(path):
    d = open(path, 'rb').read()
    for t in range(40):
        i = team_info(d, t)
        name_ptr = rel(d, i['team'] + 0xA8)
        j = name_ptr;
        while d[j:j + 2] != b'\0\0': j += 2
        name = d[name_ptr:j].decode('utf-16-be', 'replace')
        hh = d[i['home_helmet']:i['home_helmet'] + 8]; hc = d[i['home_crest']:i['home_crest'] + 8]
        print(f"{t:2d} {name[:11]:11s} shell={hh[1]} crest={hc[0]:3d} home=" +
              ' '.join(f"{c & 0xFFFFFF:06x}" for c in palette(d, i['home'])))


if __name__ == '__main__':
    dump(sys.argv[1])
