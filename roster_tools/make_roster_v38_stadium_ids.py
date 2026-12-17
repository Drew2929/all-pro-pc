"""Roster v38 (Nov 7): v37 + stadium internal ids renamed after the NFL nicknames (test: Season mode may look a team stadium up by name).
Roster v37 (Nov 7): move every string we added (team names, stadium names, player names, colleges) from the
zero "slack" after the game's string pool INTO the pool itself. Season mode crashed on "new season" with every
NFL roster version, including one that only renamed teams, so the strings written outside the pool are the one
thing Season mode cannot handle (Exhibition does not care). Space inside the pool is reclaimed from the legend
biography strings (nickname, career notes, trivia) that only the old players' records referred to; those fields
are pointed at an empty string. Everything else is untouched.
usage: python make_roster_v37_strings_in_pool.py <v36.ROS> <original Roster.ROS> <out.ROS> <report>"""
import os, sys, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'franchise'))
from ros_players_v1 import Roster, PS, rel, text

src, orig, out, rep = sys.argv[1:5]
R = Roster(open(src, 'rb').read()); d = R.d
POOL0, POOL1 = 0x1F4798, 0x230300          # the game's string pool (names, bios, team + stadium text)
SLACK0, SLACK1 = 0x230300, 0x258000
TS = 0x180
STAD0, NSTAD, STADSZ = 0xB7C1C, 31, 36

def s32(o): return struct.unpack_from('>i', d, o)[0]
def strlen_bytes(p):
    j = p
    while j < len(d) - 1 and d[j:j + 2] != b'\0\0': j += 2
    return j + 2 - p

# 1) every string pointer field we know about
fields = []                       # (field offset, kind)
for i in range(R.np):
    a = R.rec(i)
    fields.append((a + 0, 'name')); fields.append((a + 4, 'name'))
    for so in range(0x118, 0x14C, 4): fields.append((a + so, 'bio'))
for t in range(R.nt):
    a = R.t0 + t * TS
    for so in (0xA8, 0xAC, 0xE8): fields.append((a + so, 'team'))
for k in range(NSTAD):
    a = STAD0 + k * STADSZ
    for so in (0, 4, 8): fields.append((a + so, 'stadium'))
targets = {}
for f, kind in fields:
    p = rel(d, f)
    targets.setdefault(p, []).append((f, kind))
in_slack = {p: refs for p, refs in targets.items() if SLACK0 <= p < SLACK1}
need = sum(strlen_bytes(p) for p in in_slack)
print('strings in the slack:', len(in_slack), 'bytes needed', need)

# 2) reclaimable pool blocks: strings referenced only by bio fields, 12+ bytes long, inside the pool
empty = None
free = []
for p, refs in targets.items():
    if not (POOL0 <= p < POOL1): continue
    if all(kind == 'bio' for _, kind in refs):
        n = strlen_bytes(p)
        if n >= 12: free.append([p, n])
free.sort(key=lambda b: -b[1])
print('reclaimable bio strings:', len(free), 'bytes', sum(n for _, n in free))
# an empty string of our own at the start of the biggest block (its old bio references move with it)
blk = free[0]; empty = blk[0]
for f, kind in targets[empty]:
    struct.pack_into('>i', d, f, empty - f + 1)
d[empty:empty + 2] = b'\0\0'; blk[0] += 2; blk[1] -= 2

# 3) move: biggest needs into biggest blocks (first fit), repoint bio refs of used blocks to the empty string
lines = []; placed = {}; used_blocks = 0
for p in sorted(in_slack, key=lambda p: -strlen_bytes(p)):
    n = strlen_bytes(p); raw = bytes(d[p:p + n])
    key = raw
    if key in placed:
        dst = placed[key]
    else:
        blk = next((b for b in free if b[1] >= n), None)
        if blk is None: raise SystemExit('pool full: cannot place ' + text(d, p))
        dst = blk[0]
        # release the old bio string: repoint every reference to the empty string, then overwrite
        for f, kind in targets.get(dst, []):
            struct.pack_into('>i', d, f, empty - f + 1)
        d[dst:dst + n] = raw
        blk[0] += n; blk[1] -= n
        if blk[1] < 12: free.remove(blk)
        placed[key] = dst; used_blocks += 1
    for f, kind in in_slack[p]:
        struct.pack_into('>i', d, f, dst - f + 1)
    lines.append(f'{text(d, dst)!r} -> {dst:#x} ({len(in_slack[p])} refs)')
# 3b) stadium internal ids follow the team nickname (lower case, no spaces) as in the original game
import re
ids = []
for t in range(24):
    nick = re.sub(r'[^a-z0-9]', '', R.team_name(t).lower())
    raw = nick.encode('utf-16-be') + b'\0\0'
    blk = next((b for b in free if b[1] >= len(raw)), None)
    if blk is None: raise SystemExit('pool full (stadium ids)')
    dst = blk[0]
    for f, kind in targets.get(dst, []): struct.pack_into('>i', d, f, empty - f + 1)
    d[dst:dst + len(raw)] = raw; blk[0] += len(raw); blk[1] -= len(raw)
    if blk[1] < 12: free.remove(blk)
    f = STAD0 + t * STADSZ + 4
    struct.pack_into('>i', d, f, dst - f + 1); ids.append(nick)
print('stadium ids:', ids)
# 4) wipe the slack
d[SLACK0:SLACK1] = bytes(SLACK1 - SLACK0)
# verify: no known pointer targets the slack; names readable
bad = [f for f, kind in fields if SLACK0 <= rel(d, f) < SLACK1]
assert not bad, bad[:5]
open(out, 'wb').write(d); open(rep, 'w').write('\n'.join(lines) + '\n')
print('moved', len(in_slack), 'strings into', used_blocks, 'pool blocks; sample:', R.name(R.team_players(33)[1]), '|', R.team_name(33), '|', text(d, rel(d, STAD0 + 0)))
