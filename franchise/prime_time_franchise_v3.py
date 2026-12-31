"""NFL Prime Time Franchise (v3: + player stats, leaders, awards, careers; v2: broadcast ticker text for ReShade) - a season/franchise companion for All-Pro Football 2K8 (ReXGlue PC recomp).

Runs a small local web server (Python standard library only) and opens the franchise screen in your browser.
- Reads team rosters and player ratings straight from the game's Roster.ROS.
- NFL schedule (17 games, 18 weeks, real divisions), standings, 14-team playoffs, Super Bowl.
- Your games: play them in NFL Prime Time (button launches the game), then type the final score. Or let the computer sim it.
- Every other game is simulated from the real roster ratings.
- Trades and free-agent signings swap players between teams IN THE GAME'S ROSTER (backup made first).
- Offseason: players age, progress or decline; the new ratings are written into the game's roster (backup first).
Franchise save: Documents\\apf2k8\\franchise\\franchise_v1.json
usage: python prime_time_franchise_v3.py [--roster PATH] [--save PATH] [--port 8728] [--no-browser]
"""
import argparse, datetime, http.server, json, math, os, random, shutil, struct, subprocess, sys, threading, \
    urllib.parse, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVES = os.path.join(ROOT, 'bin', 'saves')
DEFAULT_ROSTER = os.path.join(SAVES, 'B13EBABEBABEBABE', '54540807', '00000001', 'Roster.ROS',
                              'Roster.ROS')
DEFAULT_SAVE = os.path.join(SAVES, 'franchise', 'franchise_v1.json')
BACKUP_DIR = os.path.join(SAVES, '_backups')
PLAY_BAT = os.path.join(ROOT, 'NFL Prime Time.exe')
TICKER_FILES = []

# ------------------------------------------------------------------ roster file (layout: APF 2K8 Mod Studio, MIT)
ROOT, PS, TS = 4, 0x14C, 0x180
POS = ['QB', 'K', 'P', 'WR', 'CB', 'FS', 'SS', 'HB', 'FB', 'TE', 'OLB', 'ILB', 'C', 'G', 'T', 'DT', 'DE']
RAT = dict(spd=0xBA, agl=0xBB, pst=0xBC, stm=0xBE, kpw=0xBF, dur=0xC0, str=0xC1, jmp=0xC2, cvr=0xC3, rrt=0xC4,
           tkl=0xC6, btk=0xC7, pac=0xC8, prc=0xC9, cat=0xCA, rbk=0xCB, pbk=0xCC, sec=0xCD, prs=0xCE, rco=0xCF,
           kac=0xD0, com=0xD5, scr=0xD6, agg=0xD8)
RAT_LABEL = dict(spd='Speed', agl='Agility', pst='Arm Strength', stm='Stamina', kpw='Kick Power', dur='Durability',
                 str='Strength', jmp='Jumping', cvr='Coverage', rrt='Route Running', tkl='Tackle',
                 btk='Break Tackle', pac='Pass Accuracy', prc='Read Coverage', cat='Catch', rbk='Run Block',
                 pbk='Pass Block', sec='Secure Ball', prs='Pass Rush', rco='Run Coverage', kac='Kick Accuracy',
                 com='Composure', scr='Scramble', agg='Aggressiveness')
YEARS_PRO = [(29, 3, 5, 0)]
JERSEY = [(35, 1, 7, 0)]

# APF team slot -> NFL team. Slots 24-31 hold the unused online teams: their players are the free-agent pool.
SLOT_TEAM = {0: 'PHI', 1: 'NYJ', 2: 'CHI', 3: 'CAR', 4: 'DEN', 5: 'MIA', 6: 'WAS', 7: 'DET', 8: 'DAL', 9: 'GB',
             10: 'PIT', 11: 'NYG', 12: 'LAR', 13: 'NE', 14: 'CLE', 15: 'KC', 16: 'LV', 17: 'HOU', 18: 'SEA',
             19: 'ARI', 20: 'SF', 21: 'TB', 22: 'ATL', 23: 'MIN', 32: 'BUF', 33: 'BAL', 34: 'CIN', 35: 'IND',
             36: 'JAX', 37: 'TEN', 38: 'LAC', 39: 'NO'}
FA_SLOTS = list(range(24, 32))
TEAM_NAME = dict(PHI='Philadelphia Eagles', NYJ='New York Jets', CHI='Chicago Bears', CAR='Carolina Panthers',
                 DEN='Denver Broncos', MIA='Miami Dolphins', WAS='Washington Commanders', DET='Detroit Lions',
                 DAL='Dallas Cowboys', GB='Green Bay Packers', PIT='Pittsburgh Steelers', NYG='New York Giants',
                 LAR='Los Angeles Rams', NE='New England Patriots', CLE='Cleveland Browns',
                 KC='Kansas City Chiefs', LV='Las Vegas Raiders', HOU='Houston Texans', SEA='Seattle Seahawks',
                 ARI='Arizona Cardinals', SF='San Francisco 49ers', TB='Tampa Bay Buccaneers',
                 ATL='Atlanta Falcons', MIN='Minnesota Vikings', BUF='Buffalo Bills', BAL='Baltimore Ravens',
                 CIN='Cincinnati Bengals', IND='Indianapolis Colts', JAX='Jacksonville Jaguars',
                 TEN='Tennessee Titans', LAC='Los Angeles Chargers', NO='New Orleans Saints')
DIVS = {'AFC East': ['BUF', 'MIA', 'NE', 'NYJ'], 'AFC North': ['BAL', 'CIN', 'CLE', 'PIT'],
        'AFC South': ['HOU', 'IND', 'JAX', 'TEN'], 'AFC West': ['DEN', 'KC', 'LV', 'LAC'],
        'NFC East': ['DAL', 'NYG', 'PHI', 'WAS'], 'NFC North': ['CHI', 'DET', 'GB', 'MIN'],
        'NFC South': ['ATL', 'CAR', 'NO', 'TB'], 'NFC West': ['ARI', 'LAR', 'SF', 'SEA']}
TEAM_DIV = {t: d for d, ts in DIVS.items() for t in ts}
CONF_DIVS = {c: [d for d in DIVS if d.startswith(c)] for c in ('AFC', 'NFC')}


def _s32(d, o): return struct.unpack_from('>i', d, o)[0]
def _u32(d, o): return struct.unpack_from('>I', d, o)[0]
def _rel(d, f): return f + _s32(d, f) - 1


def _get_bits(d, base, parts):
    v = 0
    for off, sh, w, vs in parts:
        v |= ((d[base + off] >> sh) & ((1 << w) - 1)) << vs
    return v


def _set_bits(d, base, parts, val):
    for off, sh, w, vs in parts:
        m = (1 << w) - 1
        d[base + off] = (d[base + off] & ~(m << sh) & 0xFF) | (((val >> vs) & m) << sh)


def _text(d, p):
    if not 0 <= p < len(d):
        return '?'
    j = p
    while j < len(d) - 1 and j - p < 200 and d[j:j + 2] != b'\0\0':
        j += 2
    return d[p:j].decode('utf-16-be', 'replace')


class RosterFile:
    def __init__(self, path):
        self.path = path
        self.d = bytearray(open(path, 'rb').read())
        self.p0 = _rel(self.d, ROOT + 4)
        self.t0 = _rel(self.d, ROOT + 8 * 4 + 4)
        self.np = _u32(self.d, ROOT)

    def rec(self, i): return self.p0 + i * PS

    def team_ptr_fields(self, slot):
        tb = self.t0 + slot * TS
        return [tb + 4 * s for s in range(self.d[tb + 0xC5])]

    def team_players(self, slot):
        return [(_rel(self.d, f) - self.p0) // PS for f in self.team_ptr_fields(slot)]

    def player(self, i):
        a = self.rec(i)
        pos = self.d[a + 52]
        return dict(id=i, name=(_text(self.d, _rel(self.d, a + 4)) + ' ' + _text(self.d, _rel(self.d, a))).strip(),
                    pos=POS[pos] if pos < len(POS) else '?', num=_get_bits(self.d, a, JERSEY),
                    yp=_get_bits(self.d, a, YEARS_PRO), r={k: self.d[a + o] for k, o in RAT.items()})

    def set_rating(self, i, k, v): self.d[self.rec(i) + RAT[k]] = max(1, min(99, int(round(v))))
    def set_years_pro(self, i, v): _set_bits(self.d, self.rec(i), YEARS_PRO, max(0, min(31, v)))

    def swap(self, slot_a, player_a, slot_b, player_b):
        """Exchange two players' team memberships (pointer swap; counts stay the same)."""
        fa = self.team_ptr_fields(slot_a)[self.team_players(slot_a).index(player_a)]
        fb = self.team_ptr_fields(slot_b)[self.team_players(slot_b).index(player_b)]
        ta, tb = _rel(self.d, fa), _rel(self.d, fb)
        struct.pack_into('>i', self.d, fa, tb + 1 - fa)
        struct.pack_into('>i', self.d, fb, ta + 1 - fb)
        assert _rel(self.d, fa) == tb and _rel(self.d, fb) == ta

    def save(self, why):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        shutil.copy2(self.path, os.path.join(BACKUP_DIR, f'roster-before-franchise-{why}-{stamp}.ROS'))
        tmp = self.path + '.franchise.tmp'
        open(tmp, 'wb').write(self.d)
        os.replace(tmp, self.path)


# ------------------------------------------------------------------ ratings -> overall / team strength
W = {'QB': dict(pac=.35, pst=.25, prc=.2, com=.1, scr=.05, spd=.05),
     'HB': dict(spd=.25, agl=.2, btk=.2, sec=.1, cat=.1, str=.1, stm=.05),
     'FB': dict(rbk=.35, str=.25, btk=.15, sec=.1, cat=.1, spd=.05),
     'WR': dict(spd=.3, cat=.3, rrt=.2, agl=.15, jmp=.05),
     'TE': dict(cat=.25, rbk=.25, rrt=.15, str=.15, spd=.2),
     'C': dict(rbk=.45, pbk=.45, str=.1), 'G': dict(rbk=.45, pbk=.45, str=.1), 'T': dict(rbk=.4, pbk=.5, str=.1),
     'DT': dict(prs=.3, str=.3, tkl=.2, rco=.15, spd=.05), 'DE': dict(prs=.4, spd=.2, str=.2, tkl=.1, rco=.1),
     'OLB': dict(tkl=.3, rco=.2, cvr=.15, spd=.15, prs=.1, str=.1),
     'ILB': dict(tkl=.35, rco=.3, cvr=.15, spd=.1, str=.1),
     'CB': dict(cvr=.4, spd=.3, agl=.15, jmp=.1, tkl=.05), 'FS': dict(cvr=.35, spd=.25, rco=.15, tkl=.15, jmp=.1),
     'SS': dict(cvr=.25, tkl=.25, rco=.25, spd=.15, jmp=.1), 'K': dict(kpw=.5, kac=.5), 'P': dict(kpw=.6, kac=.4)}
STARTERS = [('QB', 1, .20), ('HB', 1, .06), ('WR', 3, .12), ('TE', 1, .04), ('OL', 5, .15), ('DL', 4, .13),
            ('LB', 3, .10), ('CB', 3, .10), ('S', 2, .06), ('K', 1, .02), ('P', 1, .02)]
GROUP = dict(C='OL', G='OL', T='OL', DT='DL', DE='DL', OLB='LB', ILB='LB', FS='S', SS='S', FB='HB')


def overall(p):
    w = W.get(p['pos'])
    if not w:
        return 40
    raw = sum(p['r'][k] * v for k, v in w.items())
    return int(round(max(30, min(99, raw))))


def age_of(p): return 22 + p['yp']


def team_strength(players):
    by = {}
    for p in players:
        by.setdefault(GROUP.get(p['pos'], p['pos']), []).append(p['ovr'])
    s = 0.0
    for g, n, w in STARTERS:
        best = sorted(by.get(g, []), reverse=True)[:n]
        best += [35] * (n - len(best))
        s += w * sum(best) / n
    return round(s, 1)


# ------------------------------------------------------------------ schedule
def make_schedule(season, rank, rng):
    """NFL formula: 6 division, 4 vs a same-conference division, 4 vs an other-conference division,
    2 same-place vs the other two same-conference divisions, 1 same-place 17th game vs other conference."""
    games = set()
    def add(h, a): games.add((h, a))
    for d, ts in DIVS.items():
        for i in range(4):
            for j in range(i + 1, 4):
                add(ts[i], ts[j]); add(ts[j], ts[i])
    y = season - 2026
    for c in ('AFC', 'NFC'):
        ds = CONF_DIVS[c]; other = CONF_DIVS['NFC' if c == 'AFC' else 'AFC']
        pairs = [[(0, 1), (2, 3)], [(0, 2), (1, 3)], [(0, 3), (1, 2)]][y % 3]
        for a, b in pairs:
            A, B = DIVS[ds[a]], DIVS[ds[b]]
            for i in range(4):
                for j in range(4):
                    if (i + j) % 2 == 0: add(A[i], B[j])
                    else: add(B[j], A[i])
        if c == 'AFC':
            for k in range(4):
                A, B = DIVS[ds[k]], DIVS[other[(k + y) % 4]]
                for i in range(4):
                    for j in range(4):
                        if (i + j + y) % 2 == 0: add(A[i], B[j])
                        else: add(B[j], A[i])
                # 17th game: same place vs a third other-conference division
                C = DIVS[other[(k + y + 2) % 4]]
                for p in range(4):
                    a = sorted(A, key=lambda t: rank[t])[p]; b = sorted(C, key=lambda t: rank[t])[p]
                    add(a, b) if (season % 2 == 0) else add(b, a)
        # same-place vs the two remaining same-conference divisions
        for a in range(4):
            paired = [b for x in pairs for (p, q) in [x] for b in ((q,) if p == a else (p,) if q == a else ())][0]
            rest = [b for b in range(4) if b not in (a, paired)]
            for b in rest:
                if a < b:
                    A = sorted(DIVS[ds[a]], key=lambda t: rank[t]); B = sorted(DIVS[ds[b]], key=lambda t: rank[t])
                    for p in range(4):
                        add(A[p], B[p]) if (p + a + y) % 2 == 0 else add(B[p], A[p])
    return assign_weeks(balance_home(sorted(games), rng), rng)


def balance_home(games, rng):
    """Flip non-division games until every team has 8 or 9 home games."""
    games = [list(g) for g in games]
    for _ in range(2000):
        home = {t: 0 for t in TEAM_NAME}
        for h, a in games: home[h] += 1
        hi = [t for t in home if home[t] > 9]; lo = [t for t in home if home[t] < 8]
        if not hi and not lo: break
        flipped = False
        order = list(range(len(games))); rng.shuffle(order)
        for k in order:
            h, a = games[k]
            if TEAM_DIV[h] == TEAM_DIV[a]: continue
            if (home[h] > 9 and home[a] < 9) or (home[a] < 8 and home[h] > 8):
                games[k] = [a, h]; flipped = True; break
        if not flipped: break
    return [tuple(g) for g in games]


def assign_weeks(games, rng):
    """Split the 272 games into 18 weeks: every team plays once a week except one bye, byes in weeks 5-14."""
    teams = sorted(TEAM_NAME)
    for _attempt in range(200):
        remaining = {}
        for g in games:
            remaining.setdefault(frozenset(g), []).append(list(g))
        opp = {t: set() for t in teams}
        for p in remaining:
            a, b = tuple(p); opp[a].add(b); opp[b].add(a)
        had_bye = set(); weeks = []; ok = True
        for w in range(18):
            slack = [t for t in teams if t not in had_bye]
            if 4 <= w <= 13:
                left_window = 14 - w
                k = len(slack) if w == 13 else int(round(len(slack) / left_window))
                k -= k % 2
                if w == 13: k = len(slack)
            else:
                k = 0
            week = None
            for _try in range(60):
                byes = set(rng.sample(slack, k)) if k else set()
                playing = [t for t in teams if t not in byes]
                week = _match(playing, opp, rng)
                if week is not None: break
            if week is None:
                ok = False; break
            for a, b in week:
                p = frozenset((a, b)); g = remaining[p].pop(rng.randrange(len(remaining[p])))
                if not remaining[p]:
                    del remaining[p]; opp[a].discard(b); opp[b].discard(a)
                week[week.index((a, b))] = g
            had_bye |= byes
            weeks.append(week)
        if ok and not remaining:
            return weeks
    raise RuntimeError('could not build a schedule')


def _match(playing, opp, rng):
    """Perfect matching of the playing teams using games still to be played (small backtracking search)."""
    free = set(playing); out = []
    def rec():
        if not free: return True
        t = min(free, key=lambda x: (len(opp[x] & free), rng.random()))
        cands = list(opp[t] & free); rng.shuffle(cands)
        for o in cands:
            free.discard(t); free.discard(o); out.append((t, o))
            if rec(): return True
            out.pop(); free.add(t); free.add(o)
        return False
    import sys as _s
    _s.setrecursionlimit(10000)
    return list(out) if rec() else None


# ------------------------------------------------------------------ game sim
def sim_score(sh, sa, rng, neutral=False, playoff=False):
    exp_h = 21.5 + 1.1 * (sh - sa) + (0 if neutral else 1.3)
    exp_a = 21.5 + 1.1 * (sa - sh) - (0 if neutral else 1.3)
    def pts(e):
        e = max(6, e)
        td = sum(1 for _ in range(14) if rng.random() < e * 0.72 / 7 / 14)
        fg = sum(1 for _ in range(8) if rng.random() < e * 0.28 / 3 / 8)
        s = td * 7 + fg * 3
        if td and rng.random() < 0.06: s -= 1
        if rng.random() < 0.03: s += 2
        return s
    h, a = pts(exp_h), pts(exp_a)
    if h == a:
        if not playoff and rng.random() < 0.25:
            return h, a
        if rng.random() < 0.5 + (sh - sa) / 100: h += 3
        else: a += 3
    return h, a


# ------------------------------------------------------------------ player stats (simulated box scores)
STAT_KEYS = ['gp', 'p_att', 'p_cmp', 'p_yds', 'p_td', 'p_int', 'r_att', 'r_yds', 'r_td', 'rec', 'rc_yds', 'rc_td',
             'tkl', 'sck', 'int', 'ff', 'fg_m', 'fg_a', 'xp_m', 'xp_a', 'punts', 'punt_yds']


def depth(players):
    """Starters by position group from the ratings (best first)."""
    by = {}
    for p in players:
        by.setdefault(p['pos'], []).append(p)
    for k in by: by[k].sort(key=lambda p: -p['ovr'])
    return by


def sim_box(players, pts, opp_pts, rng):
    """One team's box score for a game it scored `pts` in. Returns {player id: {stat: value}}."""
    out = {}
    def add(p, **kw):
        d = out.setdefault(p['id'], {}); d['name'] = p['name']; d['pos'] = p['pos']
        for k, v in kw.items(): d[k] = d.get(k, 0) + v
    by = depth(players)
    qbs, hbs, wrs, tes, fbs = by.get('QB', []), by.get('HB', []), by.get('WR', []), by.get('TE', []), by.get('FB', [])
    if not qbs or not hbs or not wrs: return out
    tds = max(0, pts // 7); fgs = max(0, (pts - tds * 7) // 3)
    if pts and tds == 0 and fgs == 0: fgs = 1
    # plays: more yards when the team scores more, some randomness
    total_yds = int(rng.gauss(300 + 7 * pts, 45)); total_yds = max(150, min(600, total_yds))
    pass_share = max(0.42, min(0.75, rng.gauss(0.60, 0.07) + (0.06 if pts < opp_pts else -0.03)))
    pass_yds = int(total_yds * pass_share); rush_yds = total_yds - pass_yds
    qb = qbs[0]
    acc = qb['r']['pac'] / 100.0
    att = max(18, min(52, int(rng.gauss(32 + (6 if pts < opp_pts else 0), 5))))
    cmp = max(8, min(att, int(att * (0.50 + acc * 0.22) + rng.gauss(0, 2))))
    pass_td = sum(1 for _ in range(tds) if rng.random() < 0.62)
    ints = sum(1 for _ in range(3) if rng.random() < (1.15 - acc) * 0.9)
    add(qb, gp=1, p_att=att, p_cmp=cmp, p_yds=pass_yds, p_td=pass_td, p_int=ints)
    # receivers split the passing yards
    targets = wrs[:3] + tes[:1] + hbs[:1]
    weights = [0.30, 0.22, 0.14, 0.17, 0.12][:len(targets)]
    weights = [w * (0.6 + t['ovr'] / 100.0) for w, t in zip(weights, targets)]
    tot = sum(weights); left = pass_yds; left_c = cmp; left_td = pass_td
    for j, (t, w) in enumerate(zip(targets, weights)):
        share = w / tot
        y = left if j == len(targets) - 1 else int(pass_yds * share * rng.uniform(0.7, 1.3))
        c = left_c if j == len(targets) - 1 else max(0, min(left_c, int(cmp * share * rng.uniform(0.7, 1.3))))
        y = min(y, left); c = min(c, left_c); left -= y; left_c -= c
        td = 0
        for _ in range(left_td):
            if rng.random() < share * 1.4: td += 1
        td = min(td, left_td); left_td -= td
        if c or y: add(t, gp=1, rec=c, rc_yds=y, rc_td=td)
    if left_td and targets: add(targets[0], rc_td=left_td)
    # rushers
    rushers = hbs[:2] + ([qb] if qb['r']['scr'] > 60 else []) + fbs[:1]
    rw = [0.62, 0.22, 0.12, 0.04][:len(rushers)]
    tot = sum(rw); left = rush_yds; rush_td = tds - pass_td; left_td = rush_td
    for j, (t, w) in enumerate(zip(rushers, rw)):
        share = w / tot
        y = left if j == len(rushers) - 1 else int(rush_yds * share * rng.uniform(0.6, 1.4))
        y = min(y, left); left -= y
        a_ = max(1, int(y / rng.uniform(3.4, 5.2))) if y > 0 else rng.randint(1, 4)
        td = 0
        for _ in range(left_td):
            if rng.random() < share * 1.3: td += 1
        td = min(td, left_td); left_td -= td
        add(t, gp=1, r_att=a_, r_yds=y, r_td=td)
    if left_td and rushers: add(rushers[0], r_td=left_td)
    # kicker / punter
    ks, ps_ = by.get('K', []), by.get('P', [])
    if ks:
        fga = fgs + (1 if rng.random() < 0.25 else 0)
        add(ks[0], gp=1, fg_m=fgs, fg_a=fga, xp_m=tds, xp_a=tds + (1 if rng.random() < 0.05 else 0))
    if ps_:
        n = max(1, int(rng.gauss(4.5 - pts / 12.0, 1.3)))
        add(ps_[0], gp=1, punts=n, punt_yds=int(n * rng.gauss(45.5, 2.5)))
    # defence: tackles spread over the front seven and DBs, sacks to rushers, picks to DBs
    front = by.get('DE', [])[:2] + by.get('DT', [])[:2] + by.get('OLB', [])[:2] + by.get('ILB', [])[:2]
    dbs = by.get('CB', [])[:3] + by.get('FS', [])[:1] + by.get('SS', [])[:1]
    total_tkl = int(rng.gauss(62, 7))
    for p in front + dbs:
        base = 7.5 if p['pos'] in ('ILB', 'OLB', 'SS') else 4.5 if p['pos'] in ('DE', 'DT', 'FS') else 4.0
        t = max(0, int(rng.gauss(base * p['r']['tkl'] / 80.0, 1.8)))
        s = 0
        if p['pos'] in ('DE', 'DT', 'OLB'):
            s = sum(1 for _ in range(3) if rng.random() < p['r']['prs'] / 100.0 * 0.14)
        i_ = 1 if p['pos'] in ('CB', 'FS', 'SS', 'OLB', 'ILB') and rng.random() < p['r']['cvr'] / 100.0 * 0.07 else 0
        f = 1 if rng.random() < 0.03 else 0
        add(p, gp=1, tkl=t, sck=s, int=i_, ff=f)
    return out


def merge_stats(season_stats, box):
    for pid, d in box.items():
        key = str(pid)
        cur = season_stats.setdefault(key, dict(name=d['name'], pos=d['pos']))
        cur['name'] = d['name']; cur['pos'] = d['pos']
        for k, v in d.items():
            if k in ('name', 'pos'): continue
            cur[k] = cur.get(k, 0) + v


def leaders(season_stats, players_team):
    def top(key, n=10, minimum=None):
        rows = [dict(v, id=k, team=players_team.get(k, '')) for k, v in season_stats.items() if v.get(key, 0) > 0]
        if minimum: rows = [r for r in rows if r.get(minimum[0], 0) >= minimum[1]]
        return sorted(rows, key=lambda r: -r.get(key, 0))[:n]
    return dict(passing=top('p_yds', minimum=('p_att', 1)), rushing=top('r_yds'), receiving=top('rc_yds'),
                rec=top('rec'), p_td=top('p_td'), r_td=top('r_td'), rc_td=top('rc_td'), sacks=top('sck'),
                ints=top('int'), tackles=top('tkl'), fg=top('fg_m'))


def awards(season_stats, players_team, years):
    """MVP, Offensive + Defensive Player of the Year, Offensive + Defensive Rookie of the Year."""
    def score_off(v): return v.get('p_yds', 0) * 0.05 + v.get('p_td', 0) * 4 - v.get('p_int', 0) * 2 + \
        v.get('r_yds', 0) * 0.1 + v.get('r_td', 0) * 6 + v.get('rc_yds', 0) * 0.1 + v.get('rc_td', 0) * 6
    def score_def(v): return v.get('tkl', 0) * 1.0 + v.get('sck', 0) * 10 + v.get('int', 0) * 12 + v.get('ff', 0) * 6
    rows = [(k, v) for k, v in season_stats.items()]
    def best(fn, rookie=False):
        c = [(fn(v), k, v) for k, v in rows if fn(v) > 0 and (not rookie or years.get(k, 9) <= 0)]
        if not c: return None
        sc, k, v = max(c)
        return dict(id=k, name=v['name'], pos=v['pos'], team=players_team.get(k, ''), line=statline(v))
    return dict(mvp=best(lambda v: score_off(v) * (1.0 if v['pos'] == 'QB' else 0.85)),
                opoy=best(score_off), dpoy=best(score_def), oroy=best(score_off, True), droy=best(score_def, True))


def statline(v):
    if v.get('p_att'): return f"{v.get('p_cmp',0)}/{v.get('p_att',0)}, {v.get('p_yds',0)} yds, {v.get('p_td',0)} TD, {v.get('p_int',0)} INT"
    if v.get('r_att', 0) > v.get('rec', 0): return f"{v.get('r_att',0)} car, {v.get('r_yds',0)} yds, {v.get('r_td',0)} TD"
    if v.get('rec'): return f"{v.get('rec',0)} rec, {v.get('rc_yds',0)} yds, {v.get('rc_td',0)} TD"
    if v.get('fg_a'): return f"FG {v.get('fg_m',0)}/{v.get('fg_a',0)}, XP {v.get('xp_m',0)}/{v.get('xp_a',0)}"
    if v.get('punts'): return f"{v.get('punts',0)} punts, {v.get('punt_yds',0)/max(1,v.get('punts',1)):.1f} avg"
    return f"{v.get('tkl',0)} tkl, {v.get('sck',0)} sck, {v.get('int',0)} INT, {v.get('ff',0)} FF"


# ------------------------------------------------------------------ franchise state
class Franchise:
    def __init__(self, roster_path, save_path):
        self.roster_path, self.save_path = roster_path, save_path
        self.lock = threading.Lock()
        self.state = json.load(open(save_path)) if os.path.exists(save_path) else None

    # roster view ----------------------------------------------------
    def load_roster(self):
        return RosterFile(self.roster_path)

    def league(self, R=None):
        R = R or self.load_roster()
        teams = {}
        for slot, ab in SLOT_TEAM.items():
            ps = [R.player(i) for i in R.team_players(slot)]
            for p in ps: p['ovr'] = overall(p); p['age'] = age_of(p)
            teams[ab] = dict(slot=slot, players=ps, strength=team_strength(ps))
        fa = []
        for slot in FA_SLOTS:
            for i in R.team_players(slot):
                p = R.player(i); p['ovr'] = overall(p); p['age'] = age_of(p); p['slot'] = slot
                if p['name'].strip() and p['pos'] != '?':
                    fa.append(p)
        return teams, fa

    def save(self):
        self.write_ticker()
        os.makedirs(os.path.dirname(self.save_path), exist_ok=True)
        tmp = self.save_path + '.tmp'
        json.dump(self.state, open(tmp, 'w'), indent=1)
        os.replace(tmp, self.save_path)

    # season ----------------------------------------------------------
    def new(self, team, season=2026):
        rng = random.Random()
        rank = {t: i for d in DIVS.values() for i, t in enumerate(d)}
        self.state = dict(version=1, team=team, season=season, phase='regular', week=0,
                          schedule=make_schedule(season, rank, rng), results={}, playoffs=None, history=[],
                          log=[f'{season}: took over the {TEAM_NAME[team]}.'], created=str(datetime.datetime.now()))
        self.save()

    def strengths(self):
        teams, _ = self.league()
        return {t: v['strength'] for t, v in teams.items()}

    def key(self, w, h, a): return f'{w}:{h}:{a}'

    def standings(self):
        s = {t: dict(team=t, name=TEAM_NAME[t], div=TEAM_DIV[t], w=0, l=0, t=0, pf=0, pa=0, dw=0, dl=0)
             for t in TEAM_NAME}
        for k, (hs, as_) in self.state['results'].items():
            w, h, a = k.split(':'); w = int(w)
            if w >= 18: continue
            for t, f, ag in ((h, hs, as_), (a, as_, hs)):
                s[t]['pf'] += f; s[t]['pa'] += ag
                if f > ag: s[t]['w'] += 1
                elif f < ag: s[t]['l'] += 1
                else: s[t]['t'] += 1
            if TEAM_DIV[h] == TEAM_DIV[a]:
                if hs > as_: s[h]['dw'] += 1; s[a]['dl'] += 1
                elif as_ > hs: s[a]['dw'] += 1; s[h]['dl'] += 1
        for v in s.values():
            g = v['w'] + v['l'] + v['t']
            v['pct'] = round((v['w'] + 0.5 * v['t']) / g, 3) if g else 0.0
        return s

    def order(self, teams, s):
        return sorted(teams, key=lambda t: (-s[t]['pct'], -(s[t]['dw'] - s[t]['dl']), -(s[t]['pf'] - s[t]['pa']),
                                            -s[t]['pf'], t))

    def seeds(self, conf):
        s = self.standings()
        winners = [self.order(DIVS[d], s)[0] for d in CONF_DIVS[conf]]
        winners = self.order(winners, s)
        rest = self.order([t for d in CONF_DIVS[conf] for t in DIVS[d] if t not in winners], s)
        return winners + rest[:3]

    def my_game(self, week):
        me = self.state['team']
        if week < 18:
            for h, a in self.state['schedule'][week]:
                if me in (h, a): return h, a
            return None
        for g in self.playoff_games(week):
            if me in g[:2]: return g[0], g[1]
        return None

    def week_games(self, week):
        return [tuple(g) for g in self.state['schedule'][week]] if week < 18 else \
            [(g[0], g[1]) for g in self.playoff_games(week)]

    # playoffs: weeks 18 (wild card), 19 (divisional), 20 (conference), 21 (Super Bowl)
    def playoff_games(self, week):
        P = self.state['playoffs']
        if not P: return []
        return [tuple(g) for g in P['rounds'].get(str(week), [])]

    def start_playoffs(self):
        seeds = {c: self.seeds(c) for c in ('AFC', 'NFC')}
        rounds = {'18': []}
        for c in ('AFC', 'NFC'):
            sd = seeds[c]
            rounds['18'] += [[sd[1], sd[6], c], [sd[2], sd[5], c], [sd[3], sd[4], c]]
        self.state['playoffs'] = dict(seeds=seeds, rounds=rounds, alive={c: list(seeds[c]) for c in seeds})
        self.state['phase'] = 'playoffs'

    def winner(self, week, h, a):
        r = self.state['results'].get(self.key(week, h, a))
        if not r: return None
        return h if r[0] > r[1] else a

    def advance_playoffs(self, week):
        P = self.state['playoffs']
        for h, a, c in P['rounds'][str(week)]:
            loser = a if self.winner(week, h, a) == h else h
            if c in P['alive'] and loser in P['alive'][c]: P['alive'][c].remove(loser)
        if week == 18 or week == 19:
            nxt = []
            for c in ('AFC', 'NFC'):
                alive = [t for t in P['seeds'][c] if t in P['alive'][c]]  # seed order = reseeding
                if week == 18:
                    nxt += [[alive[0], alive[3], c], [alive[1], alive[2], c]]
                else:
                    nxt += [[alive[0], alive[1], c]]
            P['rounds'][str(week + 1)] = nxt
        elif week == 20:
            a, n = P['alive']['AFC'][0], P['alive']['NFC'][0]
            P['rounds']['21'] = [[a, n, 'SB']] if self.state['season'] % 2 == 0 else [[n, a, 'SB']]
        elif week == 21:
            h, a, _ = P['rounds']['21'][0]
            champ = self.winner(21, h, a)
            self.state['champion'] = champ
            self.state['phase'] = 'offseason'
            aw = self.season_awards()
            self.state['history'].append(dict(season=self.state['season'], champion=champ,
                                              my_record=self.record(self.state['team']), awards=aw))
            if aw.get('mvp'): self.state['log'].append(f"{self.state['season']}: MVP {aw['mvp']['name']} ({aw['mvp']['team']}).")
            self.state['log'].append(f"{self.state['season']}: {TEAM_NAME[champ]} won the Super Bowl.")

    def season_stats(self, season=None, part='regular'):
        b = self.state.get('stats', {}).get(str(season or self.state['season']), {})
        return b.get(part, {}), b.get('team', {})

    def season_awards(self, season=None):
        stats, pteam = self.season_stats(season)
        years = {}
        try:
            teams, _ = self.league()
            for t, v in teams.items():
                for p in v['players']: years[str(p['id'])] = p['yp']
        except Exception:
            pass
        return awards(stats, pteam, years)

    def career(self, pid):
        rows = []
        for season, b in sorted(self.state.get('stats', {}).items()):
            v = b.get('regular', {}).get(str(pid))
            if v: rows.append(dict(v, season=season, team=b.get('team', {}).get(str(pid), '')))
        return rows

    def record(self, t):
        s = self.standings()[t]
        return f"{s['w']}-{s['l']}" + (f"-{s['t']}" if s['t'] else '')

    def enter(self, week, h, a, hs, as_, teams=None):
        if week >= 18 and hs == as_:
            raise ValueError('Playoff games cannot end in a tie.')
        self.state['results'][self.key(week, h, a)] = [int(hs), int(as_)]
        # box scores -> season stats (regular season + playoffs kept apart)
        teams = teams or self.league()[0]
        rng = random.Random()
        bucket = self.state.setdefault('stats', {}).setdefault(str(self.state['season']), {})
        box = {}
        box.update(sim_box(teams[h]['players'], int(hs), int(as_), rng))
        box.update(sim_box(teams[a]['players'], int(as_), int(hs), rng))
        merge_stats(bucket.setdefault('playoffs' if week >= 18 else 'regular', {}), box)
        self.state.setdefault('boxes', {})[self.key(week, h, a)] = {str(k): v for k, v in box.items()}
        for pid, d in box.items():
            bucket.setdefault('team', {})[str(pid)] = h if any(p['id'] == pid for p in teams[h]['players']) else a

    def sim_week(self, include_mine=False):
        st = self.state
        if st['phase'] not in ('regular', 'playoffs'):
            return
        w = st['week']; rng = random.Random(); teams, _ = self.league(); S = {t: v['strength'] for t, v in teams.items()}
        mine = self.my_game(w)
        for h, a in self.week_games(w):
            if self.key(w, h, a) in st['results']: continue
            if mine and (h, a) == mine and not include_mine: continue
            hs, as_ = sim_score(S[h], S[a], rng, neutral=(w == 21), playoff=w >= 18)
            self.enter(w, h, a, hs, as_, teams)
        if all(self.key(w, h, a) in st['results'] for h, a in self.week_games(w)):
            self.next_week()

    def next_week(self):
        st = self.state; w = st['week']
        if w < 17:
            st['week'] = w + 1
        elif w == 17:
            self.start_playoffs(); st['week'] = 18
            if st['team'] not in st['playoffs']['seeds'][TEAM_DIV[st['team']][:3]]:
                st['log'].append(f"{st['season']}: missed the playoffs at {self.record(st['team'])}.")
        else:
            self.advance_playoffs(w)
            if st['phase'] == 'playoffs':
                st['week'] = w + 1

    # trades / free agency (these write Roster.ROS) -----------------------------------
    def value(self, p):
        age = p['age']
        mult = 1.15 if age <= 25 else 1.0 if age <= 29 else 0.85 if age <= 32 else 0.65
        return (p['ovr'] - 40) ** 1.6 * mult * (1.4 if p['pos'] == 'QB' else 1.0)

    def trade(self, give_id, other, get_id, apply=True):
        teams, _ = self.league()
        me = self.state['team']
        give = next(p for p in teams[me]['players'] if p['id'] == give_id)
        get = next(p for p in teams[other]['players'] if p['id'] == get_id)
        vg, vr = self.value(give), self.value(get)
        accept = vg >= vr * 1.08
        msg = (f"{TEAM_NAME[other]} {'ACCEPT' if accept else 'decline'}: {give['name']} ({give['pos']} {give['ovr']}) "
               f"for {get['name']} ({get['pos']} {get['ovr']}).")
        if accept and apply:
            R = self.load_roster()
            R.swap(teams[me]['slot'], give_id, teams[other]['slot'], get_id)
            R.save('trade')
            self.state['log'].append(f"{self.state['season']} wk{self.state['week'] + 1}: traded {give['name']} "
                                     f"to {other} for {get['name']}.")
        return accept, msg

    def sign(self, release_id, fa_id):
        teams, fa = self.league()
        me = self.state['team']
        rel = next(p for p in teams[me]['players'] if p['id'] == release_id)
        f = next(p for p in fa if p['id'] == fa_id)
        R = self.load_roster()
        R.swap(teams[me]['slot'], release_id, f['slot'], fa_id)
        R.save('signing')
        self.state['log'].append(f"{self.state['season']}: signed {f['name']} ({f['pos']} {f['ovr']}), "
                                 f"released {rel['name']}.")
        return f"Signed {f['name']}, released {rel['name']} to free agency."

    # offseason ------------------------------------------------------------------------
    def offseason(self):
        """Age every player one year; young players improve, veterans decline. Written to Roster.ROS."""
        st = self.state
        if st['phase'] != 'offseason':
            raise ValueError('The offseason starts after the Super Bowl.')
        rng = random.Random()
        R = self.load_roster()
        changes = []
        slots = list(SLOT_TEAM) + FA_SLOTS
        for slot in slots:
            for i in R.team_players(slot):
                p = R.player(i)
                if not p['name'].strip(): continue
                age = age_of(p)
                base = 3.0 if age <= 23 else 2.0 if age <= 25 else 1.0 if age <= 27 else 0.0 if age <= 29 else \
                    -1.5 if age <= 31 else -3.0 if age <= 33 else -4.5
                before = overall(p)
                for k in RAT:
                    v = p['r'][k]
                    if v <= 15: continue  # position-irrelevant ratings stay put
                    phys = k in ('spd', 'agl', 'jmp', 'stm', 'str')
                    delta = base + rng.gauss(0, 1.6)
                    if phys and base < 0: delta *= 1.3
                    if not phys and base < 0: delta *= 0.6
                    R.set_rating(i, k, v + delta)
                R.set_years_pro(i, p['yp'] + 1)
                if slot in SLOT_TEAM and SLOT_TEAM[slot] == st['team']:
                    after = overall(R.player(i))
                    changes.append(dict(name=p['name'], pos=p['pos'], age=age + 1, before=before, after=after))
        R.save('offseason')
        st['season'] += 1
        rank = {}
        s = self.standings()
        for d, ts in DIVS.items():
            for n, t in enumerate(self.order(ts, s)): rank[t] = n
        st.update(phase='regular', week=0, results={}, playoffs=None, champion=None,
                  schedule=make_schedule(st['season'], rank, rng))
        st['log'].append(f"{st['season']}: new season. Players aged one year (written to the game roster).")
        st['last_offseason'] = sorted(changes, key=lambda c: c['after'] - c['before'])
        return st['last_offseason']

    # broadcast ticker (ReShade PrimeTimeTicker.fx, F10) -----------------------------------
    def ticker_text(self):
        st = self.state
        if not st:
            return 'NFL PRIME TIME 2027   *   '
        parts = [f"NFL PRIME TIME {st['season']}"]
        me = st['team']
        w = st['week']
        def label(wk):
            return f'WEEK {wk + 1}' if wk < 18 else {18: 'WILD CARD', 19: 'DIVISIONAL', 20: 'CONF. CHAMPIONSHIPS',
                                                     21: 'SUPER BOWL'}[wk]
        # last finished week's scores
        prev = w - 1 if st['phase'] != 'offseason' else min(w, 21)
        if prev >= 0:
            games = self.week_games(prev) if prev >= 18 else [tuple(g) for g in st['schedule'][prev]]
            res = []
            for h, a in games:
                r = st['results'].get(self.key(prev, h, a))
                if r: res.append(f'{a} {r[1]}  {h} {r[0]}')
            if res: parts.append(f'{label(prev)} FINALS: ' + '   |   '.join(res))
        # this week
        if st['phase'] in ('regular', 'playoffs'):
            games = self.week_games(w)
            ups = [f'{a} AT {h}' for h, a in games if self.key(w, h, a) not in st['results']]
            if ups: parts.append(f'{label(w)}: ' + '   |   '.join(ups))
            mine = self.my_game(w)
            if mine: parts.insert(1, f'TODAY: {TEAM_NAME[mine[1]].upper()} ({self.record(mine[1])}) AT '
                                     f'{TEAM_NAME[mine[0]].upper()} ({self.record(mine[0])})')
        # division leaders
        s_ = self.standings()
        lead = []
        for d, ts in DIVS.items():
            t = self.order(ts, s_)[0]; x = s_[t]
            lead.append(f"{d.upper()}: {t} {x['w']}-{x['l']}" + (f"-{x['t']}" if x['t'] else ''))
        parts.append('DIVISION LEADERS: ' + '   |   '.join(lead))
        try:
            stats, pteam = self.season_stats()
            L = leaders(stats, pteam)
            top = []
            if L['passing']: v = L['passing'][0]; top.append(f"PASSING: {v['name'].upper()} ({v['team']}) {v['p_yds']} YDS {v['p_td']} TD")
            if L['rushing']: v = L['rushing'][0]; top.append(f"RUSHING: {v['name'].upper()} ({v['team']}) {v['r_yds']} YDS {v['r_td']} TD")
            if L['receiving']: v = L['receiving'][0]; top.append(f"RECEIVING: {v['name'].upper()} ({v['team']}) {v['rec']} REC {v['rc_yds']} YDS")
            if L['sacks']: v = L['sacks'][0]; top.append(f"SACKS: {v['name'].upper()} ({v['team']}) {v['sck']}")
            if top: parts.append('LEAGUE LEADERS: ' + '   |   '.join(top))
        except Exception:
            pass
        parts.append(f"{TEAM_NAME[me].upper()} {self.record(me)}")
        if st.get('champion'): parts.append(f"SUPER BOWL CHAMPIONS: {TEAM_NAME[st['champion']].upper()}")
        return '   *   '.join(parts) + '   *   '

    def write_ticker(self):
        try:
            import ticker_text_v1
            paths = [p for p in TICKER_FILES if os.path.isdir(os.path.dirname(p))]
            ticker_text_v1.write(self.ticker_text(), paths)
        except Exception as e:
            print('ticker not written:', e)

    # api view ----------------------------------------------------------------------------
    def view(self):
        st = self.state
        if not st:
            teams, _ = self.league()
            return dict(new=True, teams=[dict(ab=t, name=TEAM_NAME[t], div=TEAM_DIV[t],
                                              strength=teams[t]['strength']) for t in sorted(TEAM_NAME)])
        s = self.standings()
        w = st['week']
        games = []
        for h, a in (self.week_games(w) if st['phase'] in ('regular', 'playoffs') else []):
            r = st['results'].get(self.key(w, h, a))
            games.append(dict(h=h, a=a, hs=r[0] if r else None, as_=r[1] if r else None))
        mine = self.my_game(w) if st['phase'] in ('regular', 'playoffs') else None
        sched = []
        me = st['team']
        for wk in range(18):
            g = next(((h, a) for h, a in st['schedule'][wk] if me in (h, a)), None)
            r = st['results'].get(self.key(wk, *g)) if g else None
            sched.append(dict(week=wk + 1, h=g[0] if g else None, a=g[1] if g else None,
                              hs=r[0] if r else None, as_=r[1] if r else None))
        return dict(new=False, team=me, name=TEAM_NAME[me], season=st['season'], phase=st['phase'], week=w,
                    week_label=(f'Week {w + 1}' if w < 18 else
                                {18: 'Wild Card', 19: 'Divisional', 20: 'Conference Championship',
                                 21: 'Super Bowl'}[w]) if st['phase'] != 'offseason' else 'Offseason',
                    games=games, mine=list(mine) if mine else None, standings=s, divs=DIVS,
                    record=self.record(me), sched=sched, log=st['log'][-30:], champion=st.get('champion'),
                    playoffs=st.get('playoffs'), names=TEAM_NAME, history=st['history'],
                    last_offseason=st.get('last_offseason'),
                    po={k: v for k, v in st['results'].items() if int(k.split(':')[0]) >= 18})


# ------------------------------------------------------------------ web server
def game_running():
    if os.name != 'nt': return False
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq NFL Prime Time Game.exe'], capture_output=True, text=True).stdout
        return 'NFL Prime Time Game.exe' in out
    except Exception:
        return False


class Handler(http.server.BaseHTTPRequestHandler):
    F: Franchise = None

    def log_message(self, *a): pass

    def send(self, code, body, ctype='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path in ('/', '/index.html'):
                return self.send(200, open(os.path.join(HERE, 'franchise_ui_v2.html'), 'rb').read(),
                                 'text/html; charset=utf-8')
            F = self.F
            with F.lock:
                if u.path == '/api/state':
                    return self.send(200, F.view())
                if u.path == '/api/team':
                    q = urllib.parse.parse_qs(u.query); t = q.get('t', [F.state['team'] if F.state else 'PHI'])[0]
                    teams, _ = F.league()
                    ps = sorted(teams[t]['players'], key=lambda p: (POS.index(p['pos']) if p['pos'] in POS else 99,
                                                                     -p['ovr']))
                    return self.send(200, dict(team=t, name=TEAM_NAME[t], strength=teams[t]['strength'], players=ps,
                                               labels=RAT_LABEL))
                if u.path == '/api/fa':
                    _, fa = F.league()
                    return self.send(200, sorted(fa, key=lambda p: -p['ovr'])[:150])
                if u.path == '/api/stats':
                    q = urllib.parse.parse_qs(u.query)
                    season = q.get('season', [str(F.state['season'])])[0]; part = q.get('part', ['regular'])[0]
                    stats, pteam = F.season_stats(season, part)
                    t = q.get('team', [None])[0]
                    if t:
                        rows = sorted([dict(v, id=k) for k, v in stats.items() if pteam.get(k) == t],
                                      key=lambda r: (POS.index(r['pos']) if r['pos'] in POS else 99, -(r.get('p_yds', 0) + r.get('r_yds', 0) + r.get('rc_yds', 0) + r.get('tkl', 0))))
                        return self.send(200, dict(team=t, rows=rows, seasons=sorted(F.state.get('stats', {}))))
                    return self.send(200, dict(leaders=leaders(stats, pteam), awards=F.season_awards(season) if part == 'regular' else None,
                                               seasons=sorted(F.state.get('stats', {})), season=season, part=part))
                if u.path == '/api/box':
                    q = urllib.parse.parse_qs(u.query); k = q.get('k', [''])[0]
                    box = F.state.get('boxes', {}).get(k, {})
                    return self.send(200, dict(key=k, rows=sorted(box.values(), key=lambda r: -(r.get('p_yds', 0) + r.get('r_yds', 0) + r.get('rc_yds', 0) + r.get('tkl', 0)))))
                if u.path == '/api/career':
                    q = urllib.parse.parse_qs(u.query); pid = q.get('id', ['0'])[0]
                    return self.send(200, dict(id=pid, rows=F.career(pid)))
                if u.path == '/api/power':
                    teams, _ = F.league()
                    return self.send(200, sorted([dict(t=t, name=TEAM_NAME[t], s=v['strength'])
                                                  for t, v in teams.items()], key=lambda x: -x['s']))
            self.send(404, {'error': 'not found'})
        except Exception as e:
            self.send(500, {'error': f'{type(e).__name__}: {e}'})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        F = self.F
        try:
            with F.lock:
                writes_roster = u.path in ('/api/trade', '/api/sign', '/api/offseason')
                if writes_roster and game_running() and not body.get('dry'):
                    return self.send(409, {'error': 'Close NFL Prime Time first - the game has the roster open.'})
                if u.path == '/api/new':
                    F.new(body['team']); return self.send(200, F.view())
                if u.path == '/api/score':
                    w = F.state['week']; h, a = F.my_game(w)
                    F.enter(w, h, a, int(body['hs']), int(body['as']))
                    F.sim_week(); F.save(); return self.send(200, F.view())
                if u.path == '/api/sim':
                    F.sim_week(include_mine=bool(body.get('mine'))); F.save(); return self.send(200, F.view())
                if u.path == '/api/simto':
                    target = body.get('until', 'regular')
                    for _ in range(40):
                        if F.state['phase'] == 'offseason': break
                        if target == 'regular' and F.state['phase'] != 'regular': break
                        w = F.state['week']; mine = F.my_game(w)
                        if mine and F.key(w, *mine) not in F.state['results'] and not body.get('mine'): break
                        F.sim_week(include_mine=bool(body.get('mine')))
                    F.save(); return self.send(200, F.view())
                if u.path == '/api/trade':
                    ok, msg = F.trade(int(body['give']), body['team'], int(body['get']), apply=not body.get('dry'))
                    F.save(); return self.send(200, dict(ok=ok, msg=msg))
                if u.path == '/api/sign':
                    msg = F.sign(int(body['release']), int(body['fa'])); F.save()
                    return self.send(200, dict(ok=True, msg=msg))
                if u.path == '/api/offseason':
                    ch = F.offseason(); F.save(); return self.send(200, dict(ok=True, changes=ch))
                if u.path == '/api/play':
                    F.write_ticker()
                    if os.name == 'nt' and os.path.exists(PLAY_BAT):
                        subprocess.Popen(['cmd', '/c', 'start', '', PLAY_BAT], cwd=os.path.dirname(PLAY_BAT))
                        return self.send(200, dict(ok=True, msg='Launching NFL Prime Time...'))
                    return self.send(200, dict(ok=False, msg='Launch the game yourself: ' + PLAY_BAT))
                if u.path == '/api/reset':
                    if os.path.exists(F.save_path):
                        os.replace(F.save_path, F.save_path + '.old-' +
                                   datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
                    F.state = None; return self.send(200, F.view())
            self.send(404, {'error': 'not found'})
        except Exception as e:
            self.send(400, {'error': f'{e}'})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--roster', default=DEFAULT_ROSTER); ap.add_argument('--save', default=DEFAULT_SAVE)
    ap.add_argument('--port', type=int, default=8728); ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    if not os.path.exists(a.roster):
        print('Roster not found:', a.roster); input('Press Enter'); return
    Handler.F = Franchise(a.roster, a.save)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    url = f'http://127.0.0.1:{a.port}/'
    print('NFL Prime Time Franchise running at', url)
    print('Roster:', a.roster); print('Franchise save:', a.save)
    print('Keep this window open while you use the franchise. Close it to quit.')
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


if __name__ == '__main__':
    main()
