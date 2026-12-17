"""Read real player season stats out of an APF 2K8 Season save (SeasonN.FXG) (v1, Nov 7).
Layout found from a simmed 2026 season matched against the in-game league leaders:
  file +0x350 = full copy of the roster (same layout as Roster.ROS); player record +0xE0 (u16) = index of the
  player's season stat line in roster table 10 (+0xC1B30, 188-byte lines, big-endian u16 fields):
  +4 games played (incl. playoffs)  +8 rush att  +10 rush yds  +12 rush TD   +18 pass att  +20 pass cmp  +22 pass yds  +24 pass TD  +26 INT thrown
  +30 rec  +32 rec yds  +34 rec TD  +36 YAC  +40 long rec
  +42 tackles  +44 half-sacks  +46 INT  +56/+58 XP made/att  +62 long FG  +110 assists  +112 sack yds  +114 passes defended  +70 punts  +72 punt yds  +78 punt long  +80 KR  +82 KR yds  +86 PR  +88 PR yds
  +128.. FG made/att pairs for 1-29, 30-39, 40-49, 50+
usage: python season_reader_v1.py <Season1.FXG> [out.json]"""
import json, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OFF = 0x350; T10 = 0xC1B30; SZ = 188; PS = 0x14C; TS = 0x180
POS = ['QB', 'K', 'P', 'WR', 'CB', 'FS', 'SS', 'HB', 'FB', 'TE', 'OLB', 'ILB', 'C', 'G', 'T', 'DT', 'DE']
F = dict(gp=4, r_att=8, r_yds=10, r_td=12, p_att=18, p_cmp=20, p_yds=22, p_td=24, p_int=26, rec=30, rc_yds=32,
         rc_td=34, tkl=42, half_sck=44, int=46, xp_m=56, xp_a=58, fg_lng=62, punts=70, punt_yds=72, kr=80, kr_yds=82,
         pr=86, pr_yds=88, ast=110, sck_yds=112, pd=114)
def u16(d, o): return struct.unpack_from('>H', d, o)[0]
def s32(d, o): return struct.unpack_from('>i', d, o)[0]
def rel(d, f): return f + s32(d, f) - 1
def text(d, p):
    j = p
    while j < len(d) - 1 and d[j:j + 2] != b'\0\0': j += 2
    return d[p:j].decode('utf-16-be', 'replace')
def read(path):
    raw = open(path, 'rb').read(); d = raw[OFF:]
    p0 = rel(d, 4 + 4); t0 = rel(d, 4 + 8 * 4 + 4); np_ = struct.unpack_from('>I', d, 4)[0]
    team_of = {}
    for t in list(range(24)) + list(range(32, 40)):
        tb = t0 + t * TS
        for s in range(d[tb + 0xC5]): team_of[(rel(d, tb + 4 * s) - p0) // PS] = text(d, rel(d, tb + 0xAC))
    out = []
    for i, ab in team_of.items():
        a = p0 + i * PS; e = u16(d, a + 0xE0)
        if e >= 5957: continue
        line = T10 + e * SZ
        st = {k: u16(d, line + o) for k, o in F.items()}
        fg = [u16(d, line + 128 + 2 * k) for k in range(8)]          # (made, att) for 1-29, 30-39, 40-49, 50+
        st['fg_m'] = fg[0] + fg[2] + fg[4] + fg[6]; st['fg_a'] = fg[1] + fg[3] + fg[5] + fg[7]
        st['sck'] = st.pop('half_sck') / 2.0
        if not any(v for k, v in st.items() if k != 'gp'): continue
        out.append(dict(id=i, name=(text(d, rel(d, a + 4)) + ' ' + text(d, rel(d, a))).strip(),
                        pos=POS[d[a + 52]] if d[a + 52] < 17 else '?', team=ab, **st))
    return out


def games(path):
    """All season games from roster table 6 (+0xBC5B0, 199 x 24 bytes): +0 status (3 = played), +2 home slot,
    +4 away slot, +6..+10 home points by period (Q1-Q4, OT), +11..+15 away points. Games 0-191 regular season,
    192-198 playoffs (last = championship). Slot 0 is played by the user's team when it is one of the 8 extra teams."""
    raw = open(path, 'rb').read(); d = raw[OFF:]
    out = []
    for k in range(199):
        g = d[0xBC5B0 + k * 24:0xBC5B0 + k * 24 + 24]
        if g[0] != 3: continue
        out.append(dict(n=k, playoff=k >= 192, home=int.from_bytes(g[2:4], 'big'), away=int.from_bytes(g[4:6], 'big'),
                        hs=sum(g[6:11]), as_=sum(g[11:16])))
    return out
if __name__ == '__main__':
    rows = read(sys.argv[1])
    if len(sys.argv) > 2: json.dump(rows, open(sys.argv[2], 'w'), indent=1)
    for k in ('p_yds', 'r_yds', 'rc_yds', 'tkl', 'fg_m', 'punts', 'kr_yds'):
        top = sorted(rows, key=lambda r: -r[k])[:3]
        print(k, [(r['name'], r['team'], r[k]) for r in top])
