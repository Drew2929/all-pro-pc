"""APF 2K8 Roster.ROS player reader/writer (v1). Layout from APF 2K8 Mod Studio (MIT): players = root table 0
(2254 x 0x14C), teams = root table 4 (40 x 0x180), team+i*4 = roster pointers, team+0xC5 = member count.
Ratings are plain bytes at record +0xBA..0xD8; packed fields as in save_roster_players.py."""
import struct
ROOT = 4; PS = 0x14C; TS = 0x180
def u32(d, o): return struct.unpack_from('>I', d, o)[0]
def s32(d, o): return struct.unpack_from('>i', d, o)[0]
def rel(d, f): return f + s32(d, f) - 1
def table(d, i): return u32(d, ROOT + 8 * i), rel(d, ROOT + 8 * i + 4)
POS = ['QB','K','P','WR','CB','FS','SS','HB','FB','TE','OLB','ILB','C','G','T','DT','DE']
RAT = dict(spd=0xBA, agl=0xBB, pst=0xBC, bd=0xBD, stm=0xBE, kpw=0xBF, dur=0xC0, str=0xC1, jmp=0xC2, cvr=0xC3,
           rrt=0xC4, c5=0xC5, tkl=0xC6, btk=0xC7, pac=0xC8, prc=0xC9, cat=0xCA, rbk=0xCB, pbk=0xCC, sec=0xCD,
           prs=0xCE, rco=0xCF, kac=0xD0, com=0xD5, scr=0xD6, agg=0xD8)
def get_bits(r, parts):
    v = 0
    for off, sh, w, vs in parts: v |= ((r[off] >> sh) & ((1 << w) - 1)) << vs
    return v
def set_bits(r, parts, val):
    for off, sh, w, vs in parts:
        m = ((1 << w) - 1); r[off] = (r[off] & ~(m << sh) & 0xFF) | (((val >> vs) & m) << sh)
F = dict(skin=[(12,0,1,2),(13,6,2,0)], face=[(20,0,1,2),(21,6,2,0)], jersey=[(35,1,7,0)], years_pro=[(29,3,5,0)],
         tier=[(18,0,3,0)], body=[(16,6,2,0)], muscle=[(13,4,2,0)], depth1=[(26,4,3,0)], depth2=[(26,1,3,0)])
def text(d, p):
    j = p
    if not 0 <= p < len(d): return '?'
    while j < len(d) - 1 and j - p < 400 and d[j:j+2] != b'\0\0': j += 2
    return d[p:j].decode('utf-16-be', 'replace')
class Roster:
    def __init__(self, data):
        self.d = bytearray(data)
        self.np, self.p0 = table(self.d, 0); self.nt, self.t0 = table(self.d, 4)
    def rec(self, i): return self.p0 + i * PS
    def name(self, i):
        a = self.rec(i)
        return text(self.d, rel(self.d, a + 4)) + ' ' + text(self.d, rel(self.d, a + 0))
    def pos(self, i): return self.d[self.rec(i) + 52]
    def field(self, i, k): return get_bits(memoryview(self.d)[self.rec(i):self.rec(i)+PS], F[k])
    def set_field(self, i, k, v):
        a = self.rec(i); r = bytearray(self.d[a:a+PS]); set_bits(r, F[k], v); self.d[a:a+PS] = r
    def rating(self, i, k): return self.d[self.rec(i) + RAT[k]]
    def set_rating(self, i, k, v): self.d[self.rec(i) + RAT[k]] = max(0, min(99, int(v)))
    def team_players(self, t):
        tb = self.t0 + t * TS; n = self.d[tb + 0xC5]
        return [(rel(self.d, tb + 4 * s) - self.p0) // PS for s in range(n)]
    def team_name(self, t): return text(self.d, rel(self.d, self.t0 + t * TS + 0xA8))
