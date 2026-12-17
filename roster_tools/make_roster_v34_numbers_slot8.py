"""Roster v34 (Nov 6): v32 kits + NUMBERS in selector slot 8 (probe-proven: byte3 = fill, byte2 = outline; slots 0/1/2/13 are not numbers and are left as the original). Full per-team kits from the user's jersey sheets - sleeve design + accent colour,
pants design + stripe colours, socks, and number fill/outline colours, home and away, palettes topped up.
Selector layout used (8 bytes): [design, colour, colour2, colour3, ...]. Hypothesis from the game's masks:
  slot 4 jersey: colour=body, colour2/3=accent;  slot 11 sleeve: colour=body, colour2=accent shape, colour3=stripe lines
  slot 9 pants: colour=body, colour2=red-mask stripe, colour3=green-mask stripe;  slot 12 socks: colour
  slots 0/1/2/13 numbers: colour,colour2=outline, colour3=fill.
Palette entries 0 (white) 1 (black) 2 (jersey/crest base) 6 (helmet) are kept; 3,4,5 are (re)filled with
the colours each kit needs. Sleeve mask designs: 23 plain, 14 double stripes, 10 single stripe, 19 wide band,
06 shoulder yoke, 11 wings, 17 lightning bolts. Pants: 23 plain, 00 single stripe, 02 two-colour stripe,
04 triple stripe, 19 bolt.
usage: python make_roster_v34_numbers_slot8.py <v31.ROS> <out.ROS> <report>"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ros_palette_v1 as P
C = dict(white='FFFFFF', black='101010', navy='1C2B57', royal='1F47B5', rblue='1F3FB0', red='D4262E',
         cardinal='8A1E3A', purple='3B2A7A', vpurple='5A2E8A', orange='F2582A', brown='4A2A1A', green='1F4A3A',
         mgreen='0E5E5A', jgreen='1F5F3F', gold='FFB612', ravgold='C9A227', ogold='D3BC8D', sfgold='B3995D',
         silver='A5ACAF', dsilver='869397', pewter='3D3935', teal='0D6B72', aqua='1FA9A6', powder='2E8FD6',
         honolulu='2B7BD6', burg='6A1C27', yellow='FFD100', steel='1B2641', sky='5FA3DC', cblue='0085CA',
         seagreen='69BE28', kcgold='FFB81C', vikgold='FFC62F', chgold='FFC20E', tborange='FF7900',
         liongrey='B0B7BC', atlred='C62030', sfred='B31B23', tbred='C9242A', bucpewter='34302B',
         bengal='FB4F14', brown2='FF3C00', nyred='A71930')
# per team: sleeve design, pants design, then HOME and AWAY kits:
# (jersey, sleeve accent, pants, stripe1, stripe2, socks, number fill, number outline)
K = dict(
 BUF=(14, 4, ('rblue','white','white','rblue','red','white','white','red'),      ('white','rblue','white','rblue','red','white','rblue','red')),
 MIA=(10, 2, ('aqua','orange','white','aqua','orange','white','white','orange'),  ('white','aqua','white','aqua','orange','white','aqua','orange')),
 NE=(14, 2,  ('navy','red','white','navy','red','navy','white','red'),           ('white','navy','navy','red','white','navy','navy','red')),
 NYJ=(14, 0, ('jgreen','white','white','jgreen','jgreen','white','white','black'),('white','jgreen','white','jgreen','jgreen','white','jgreen','black')),
 BAL=(23, 4, ('purple','black','white','purple','black','black','white','ravgold'),('white','purple','white','purple','black','black','purple','ravgold')),
 CIN=(23, 2, ('black','bengal','white','black','bengal','black','white','bengal'),('white','black','white','black','bengal','black','black','bengal')),
 CLE=(14, 2, ('brown','brown2','white','brown','brown2','brown','white','brown2'),('white','brown','white','brown','brown2','brown','brown','brown2')),
 PIT=(19, 0, ('black','gold','gold','black','black','black','white','gold'),     ('white','gold','gold','black','black','black','black','gold')),
 HOU=(23, 2, ('steel','nyred','white','steel','nyred','steel','white','nyred'),   ('white','steel','white','steel','nyred','steel','steel','nyred')),
 IND=(14, 0, ('royal','white','white','royal','royal','white','white','white'),   ('white','royal','white','royal','royal','white','royal','royal')),
 JAX=(23, 23,('teal','black','black','black','black','black','white','black'),    ('white','teal','black','black','black','black','black','teal')),
 TEN=(10, 0, ('sky','navy','white','navy','navy','navy','navy','navy'),          ('white','navy','white','navy','navy','navy','navy','sky')),
 DEN=(23, 0, ('orange','navy','white','navy','navy','navy','white','navy'),      ('white','navy','white','navy','navy','navy','navy','orange')),
 KC=(14, 2,  ('red','white','white','red','kcgold','red','white','kcgold'),       ('white','red','white','red','kcgold','red','red','kcgold')),
 LV=(23, 0,  ('black','silver','silver','black','black','black','silver','silver'),('white','black','silver','black','black','black','black','black')),
 LAC=(17, 19,('powder','chgold','white','chgold','powder','white','white','chgold'),('white','powder','white','chgold','powder','white','powder','chgold')),
 ATL=(23, 2, ('atlred','black','white','atlred','black','black','white','black'), ('white','black','white','atlred','black','black','black','atlred')),
 CAR=(14, 2, ('black','cblue','silver','black','cblue','black','white','cblue'),  ('white','cblue','silver','black','cblue','black','black','cblue')),
 NO=(10, 0,  ('black','ogold','ogold','black','black','black','ogold','white'),   ('white','ogold','ogold','black','black','black','black','ogold')),
 TB=(23, 2,  ('tbred','bucpewter','bucpewter','tbred','tborange','tbred','white','black'),('white','bucpewter','bucpewter','tbred','tborange','tbred','tbred','bucpewter')),
 ARI=(23, 0, ('cardinal','black','white','cardinal','cardinal','cardinal','white','black'),('white','cardinal','white','cardinal','cardinal','cardinal','cardinal','black')),
 LAR=(19, 0, ('royal','yellow','yellow','royal','royal','royal','yellow','white'),('white','royal','yellow','royal','royal','royal','royal','yellow')),
 SF=(14, 2,  ('sfred','white','sfgold','sfred','white','sfred','white','black'),  ('white','sfred','sfgold','sfred','white','sfred','sfred','black')),
 SEA=(23, 0, ('navy','seagreen','navy','seagreen','seagreen','navy','white','seagreen'),('white','navy','white','navy','navy','navy','navy','seagreen')),
 DAL=(14, 0, ('white','navy','dsilver','navy','navy','navy','navy','navy'),       ('navy','white','dsilver','navy','navy','navy','white','white')),
 NYG=(14, 2, ('royal','red','white','royal','red','royal','white','white'),       ('white','red','white','royal','red','royal','red','royal')),
 PHI=(11, 4, ('mgreen','white','white','mgreen','black','mgreen','white','black'),('white','mgreen','white','mgreen','black','mgreen','mgreen','black')),
 WAS=(14, 2, ('burg','gold','white','burg','gold','burg','white','gold'),         ('white','burg','white','burg','gold','burg','burg','gold')),
 CHI=(14, 2, ('navy','orange','white','navy','orange','navy','white','orange'),   ('white','navy','white','navy','orange','navy','navy','orange')),
 DET=(14, 2, ('honolulu','liongrey','liongrey','honolulu','white','honolulu','white','liongrey'),('white','honolulu','liongrey','honolulu','white','honolulu','honolulu','liongrey')),
 GB=(14, 0,  ('green','gold','gold','green','green','green','white','gold'),      ('white','green','gold','green','green','green','green','gold')),
 MIN=(23, 2, ('vpurple','vikgold','white','vpurple','vikgold','vpurple','white','vikgold'),('white','vpurple','white','vpurple','vikgold','vpurple','vpurple','vikgold')),
)
SLOT = {0: 'PHI', 1: 'NYJ', 2: 'CHI', 3: 'CAR', 4: 'DEN', 5: 'MIA', 6: 'WAS', 7: 'DET', 8: 'DAL', 9: 'GB',
        10: 'PIT', 11: 'NYG', 12: 'LAR', 13: 'NE', 14: 'CLE', 15: 'KC', 16: 'LV', 17: 'HOU', 18: 'SEA',
        19: 'ARI', 20: 'SF', 21: 'TB', 22: 'ATL', 23: 'MIN', 32: 'BUF', 33: 'BAL', 34: 'CIN', 35: 'IND',
        36: 'JAX', 37: 'TEN', 38: 'LAC', 39: 'NO'}
NE_AWAY_SLEEVE = 6   # white jersey with navy shoulder yoke
rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def dist(a, b): return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** 0.5
src, out, rep = sys.argv[1:4]
d = bytearray(open(src, 'rb').read()); lines = []
for slot, team in SLOT.items():
    sleeve_design, pants_design, home, away = K[team]
    info = P.team_info(d, slot); cfg = info['config']
    for bank, kit, pal_off in ((0, home, info['home']), (1, away, info['away'])):
        jersey, accent, pants, s1, s2, socks, nfill, nout = kit
        pal = ['%06X' % (P.u32(d, pal_off + 4 * k) & 0xFFFFFF) for k in range(10)]
        alpha = [P.u32(d, pal_off + 4 * k) & 0xFF000000 for k in range(10)]
        idx = {}            # colour name -> palette index
        free = [3, 4, 5]
        def place(name):
            if name in idx: return idx[name]
            h = C[name]
            if name == 'white': idx[name] = 0; return 0
            if name == 'black': idx[name] = 1; return 1
            best = min(((k, dist(pal[k], h)) for k in (2, 3, 4, 5, 6)), key=lambda t: t[1])
            if best[1] < 36 and (best[0] in (2, 6) or best[0] in free or best[0] in idx.values()):
                if best[0] in free: free.remove(best[0])
                idx[name] = best[0]; return best[0]
            if not free:
                idx[name] = best[0]; lines.append(f'{team} {"home" if bank == 0 else "away"}: no palette slot for {name}, using nearest #{best[0]} {pal[best[0]]}'); return best[0]
            k = free.pop(0); pal[k] = h; d[pal_off + 4 * k:pal_off + 4 * k + 4] = struct.pack('>I', alpha[k] | int(h, 16))
            idx[name] = k; return k
        # the jersey colour must be the crest base (entry 2) for home; for away entry 2 is white already
        j = place(jersey)
        if bank == 0 and j != 2:
            pal[2] = C[jersey]; d[pal_off + 8:pal_off + 12] = struct.pack('>I', alpha[2] | int(C[jersey], 16)); idx[jersey] = j = 2
        a_ = place(accent); p_ = place(pants); s1_ = place(s1); s2_ = place(s2); so_ = place(socks); nf = place(nfill); no = place(nout)
        def sel(s): return P.rel(d, cfg + bank * 56 + s * 4)
        o = sel(4);  d[o] = 23; d[o + 1] = j; d[o + 2] = a_; d[o + 3] = a_
        o = sel(11); d[o] = NE_AWAY_SLEEVE if (team == 'NE' and bank == 1) else sleeve_design; d[o + 1] = j; d[o + 2] = a_; d[o + 3] = a_
        o = sel(9);  d[o] = pants_design; d[o + 1] = p_; d[o + 2] = s1_; d[o + 3] = s2_
        o = sel(12); d[o] = 23; d[o + 1] = so_
        for s in (8,):
            o = sel(s); d[o + 1] = no; d[o + 2] = no; d[o + 3] = nf
        lines.append(f'{team} {"home" if bank == 0 else "away"}: jersey {jersey}#{j} sleeve d{d[sel(11)]} accent {accent}#{a_} pants d{pants_design} {pants}#{p_} stripes {s1}/{s2} socks {socks}#{so_} numbers {nfill}/{nout} | palette ' + ' '.join(pal[:7]))
open(out, 'wb').write(d); open(rep, 'w').write('\r\n'.join(lines) + '\r\n'); print('\n'.join(lines))
