"""NFL Prime Time 2027 Franchise (v4, Nov 7) = v3 + the game's own Season mode as the season engine.

Flow, year after year:
  1. Play a Season in the game (Season mode). Sim or play every game, playoffs included, and save it.
  2. Here: "Import season from the game" reads the save (SeasonN.FXG): every score, the standings, the champion
     and every player's REAL season stats. The year goes into history with awards worked out from the real numbers.
  3. Offseason: players age (young players improve, veterans decline), old players retire, and a 3-round rookie
     DRAFT is held (reverse order of the standings, you pick for your team, the computer picks for the others).
  4. "Finish offseason" writes it all into the game roster (backup first; close the game). Start a NEW Season in
     the game and it is next year.
The v3 sim mode (season run inside this app) still works for teams/years you do not play in the game.

Rookies and replacements are written into free-agent records: a drafted rookie takes his team's weakest player at
the same position, who becomes a free agent. A retired player's team signs the best free agent at his position.
Every roster keeps the shape the game needs (2 QB, 1 K, 1 P, 5 WR...), no team gets more than 11 star players, and
every new name is stored INSIDE the roster's string pool (strings outside it crash Season mode).
usage: python prime_time_franchise_v4.py [--roster PATH] [--save PATH] [--port 8728] [--no-browser]
"""
import argparse, datetime, glob, http.server, json, os, random, struct, threading, urllib.parse, webbrowser
import prime_time_franchise_v3 as B
import season_reader_v1 as SR

HERE = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(B.SAVES, 'B13EBABEBABEBABE', '54540807', '00000001')
POOL0, POOL1 = 0x1F4798, 0x230300            # the roster's string pool (names, bios, team text)
CATALOG, NCAT = 0x1ECAB8, 204                # team nickname catalog (Season mode looks names up here)
STAD0, NSTAD = 0xB7C1C, 31
DRAFT_ROUNDS = 3
POS_SHARE = dict(QB=4, HB=6, FB=1, WR=13, TE=5, T=8, G=7, C=3, DE=9, DT=8, OLB=8, ILB=6, CB=12, FS=4, SS=4, K=1, P=1)

FIRST = ('James John Michael David Chris Josh Tyler Jordan Brandon Justin Marcus Darius Jalen Malik Isaiah Elijah '
         'Caleb Trey Cameron Devin Xavier Andre Terrell Jamal Tre Kendrick Deandre Jaylen Kobe Bryce Cole Mason Logan '
         'Carson Drew Luke Jake Ryan Kyle Zach Austin Blake Garrett Hunter Wyatt Connor Brady Grant Nolan Owen Ethan '
         'Aidan Colby Dillon Brock Tanner Cody Seth Dante Quincy Reggie Rashad Cedric Tavon Kenny Nate Shawn Travis '
         'Damien Lamont Corey Jarvis Keenan Omar Rico Javon Dorian Amari Zion Kam Jace Bo Ty Cade Rhett Beau Brody '
         'Landon Tristan Damon Myles Miles Quinton Maurice Desmond Antwan Jerome Keshawn Treylon Davion Ladarius').split()
LAST = ('Johnson Williams Brown Jones Miller Davis Wilson Moore Taylor Anderson Thomas Jackson White Harris Martin '
        'Thompson Robinson Clark Lewis Walker Hall Allen Young King Wright Scott Green Baker Adams Nelson Hill '
        'Campbell Mitchell Roberts Carter Phillips Evans Turner Parker Collins Edwards Stewart Morris Murphy Cook '
        'Rogers Morgan Cooper Peterson Reed Bailey Bell Howard Ward Cox Richardson Wood Watson Brooks Bennett Gray '
        'James Hughes Price Sanders Myers Long Ross Foster Powell Jenkins Perry Russell Sullivan Fisher Henderson '
        'Coleman Simmons Patterson Jordan Reynolds Hamilton Graham Wallace Woods Cole West Owens Marshall Ellis '
        'Gibson Bryant Hayes Stone Holmes Boyd Mason Dixon Hunt Palmer Black Mills Warren Pierce Lane Webb Burns '
        'Hawkins Grant Wells Knight Barnes Spencer Fields Shaw Tucker Porter Riley Lawson Dunn Hudson Carroll '
        'Bishop Banks Pope Gaines Weaver Lyons Mack Haynes Battle Bridges Sims Tate Ware Moss Ingram Glover').split()
COLLEGES = ('Alabama|Georgia|Ohio State|Michigan|LSU|Texas|Clemson|Oregon|Penn State|USC|Florida|Notre Dame|'
            'Oklahoma|Tennessee|Texas A&M|Auburn|Miami|Florida State|Wisconsin|Iowa|Utah|Washington|Ole Miss|Missouri|'
            'Kentucky|Arkansas|North Carolina|Louisville|Baylor|TCU|Kansas State|Iowa State|Minnesota|UCLA|Stanford|'
            'Pittsburgh|Boston College|Syracuse|Virginia Tech|Duke|Purdue|Illinois|Nebraska|Colorado|Arizona State|'
            'Houston|Cincinnati|UCF|Tulane|Memphis|Boise State|Toledo|Western Michigan|Appalachian State|'
            'Jackson State|South Carolina State|North Dakota State|Montana|Villanova').split('|')


class PoolWriter:
    """Writes UTF-16 strings INSIDE the roster string pool, reusing space nothing important points at."""
    def __init__(self, R):
        self.R = R; d = R.d
        refs = {}
        def add(f, kind):
            p = B._rel(d, f)
            if POOL0 <= p < POOL1: refs.setdefault(p, []).append((f, kind))
        for i in range(R.np):
            a = R.rec(i); add(a, 'name'); add(a + 4, 'name')
            for so in range(0x118, 0x14C, 4): add(a + so, 'bio')
        for t in range(40):
            for so in (0xA8, 0xAC, 0xE8): add(R.t0 + t * B.TS + so, 'team')
        for k in range(NSTAD):
            for so in (0, 4, 8): add(STAD0 + k * 36 + so, 'stad')
        for k in range(NCAT):
            for so in (0, 4, 8): add(CATALOG + k * 32 + so, 'cat')
        self.refs = refs
        self.empty = next((p for p in refs if d[p:p + 2] == b'\0\0'), None)
        self.free = []
        for p, rs in refs.items():
            if p == self.empty or not all(k == 'bio' for _, k in rs): continue
            n = self._len(p)
            if n >= 10: self.free.append([p, n])
        self.free.sort(key=lambda b: b[1])
        if self.empty is None and self.free:
            blk = self.free.pop(); self.empty = blk[0]; self._release(blk[0]); d[blk[0]:blk[0] + 2] = b'\0\0'
            if blk[1] > 12: self.free.append([blk[0] + 2, blk[1] - 2])

    def _len(self, p):
        d = self.R.d; j = p
        while j < len(d) - 1 and d[j:j + 2] != b'\0\0': j += 2
        return j + 2 - p

    def _release(self, p):
        for f, kind in self.refs.get(p, []):
            struct.pack_into('>i', self.R.d, f, self.empty - f + 1)
        self.refs.pop(p, None)

    def put(self, field, s, kind='name'):
        """Point `field` at text `s`. Reuse the field's old string in place if only this field uses it."""
        d = self.R.d; raw = s.encode('utf-16-be') + b'\0\0'
        old = B._rel(d, field)
        if POOL0 <= old < POOL1 and old != self.empty and len(self.refs.get(old, [])) == 1 and self._len(old) >= len(raw):
            d[old:old + len(raw)] = raw
            return
        blk = next((b for b in self.free if b[1] >= len(raw)), None)
        if blk is None:
            raise RuntimeError('The roster has no room left for new names (string pool full).')
        dst = blk[0]; self._release(dst)
        d[dst:dst + len(raw)] = raw
        blk[0] += len(raw); blk[1] -= len(raw)
        if blk[1] < 10: self.free.remove(blk)
        if POOL0 <= old < POOL1 and old in self.refs:
            self.refs[old] = [(f, k) for f, k in self.refs[old] if f != field]
        struct.pack_into('>i', d, field, dst - field + 1)
        self.refs.setdefault(dst, []).append((field, kind))


class Franchise4(B.Franchise):
    # ---------------------------------------------------------------- import a season played in the game
    def newest_season_file(self):
        files = glob.glob(os.path.join(SAVE_DIR, 'Season*.FXG', 'Season*.FXG'))
        return max(files, key=os.path.getmtime) if files else None

    def full_season(self, path):
        """The 32-team season (18 weeks and 17 games since 2021, 17 weeks and 16 games before; then four playoff rounds) is written beside the save by the game:
        bin/seasons/<save>.txt. Returns (year, results, champion) or None when there is no such file."""
        f = os.path.join(os.path.dirname(B.SAVES), 'seasons', os.path.basename(path) + '.txt')
        if not os.path.exists(f): return None
        L = open(f, encoding='utf-8', errors='replace').read().split('\n')
        if not L[0].startswith('APF-SEASON'): return None
        year = int(next(x for x in L if x.startswith('year ')).split()[1])
        nick = {n.split()[-1].lower(): t for t, n in B.TEAM_NAME.items()}
        slot = {}
        for x in L:
            if x.startswith('slot '): _, _, s, n = x.split(' ', 3); slot[int(s)] = nick[n.split()[-1].lower()]
        i = next(k for k, x in enumerate(L) if x.startswith('records ')); n = int(L[i].split()[1])
        out, left, champ = {}, 0, None
        old = n < 280      # seasons saved before the 18th week was added: 17 weeks, playoffs right after
        for x in L[i + 1:i + 1 + n]:
            b = bytes.fromhex(x); h, a, wk = int.from_bytes(b[2:4], 'big'), int.from_bytes(b[4:6], 'big'), b[20]
            if h == 0xFFFF or a == 0xFFFF or b[0] != 3: left += 1; continue
            hs, as_ = sum(b[6:11]), sum(b[11:16]); w = wk if wk < 17 or not old else wk + 1
            out[f'{w}:{slot[h]}:{slot[a]}'] = [hs, as_]
            if w == 21: champ = slot[h] if hs > as_ else slot[a]
        if not champ or left: raise ValueError(f'That season is not finished yet: {left} games are left. Play or simulate them all, the playoffs too, then save.')
        return year, out, champ

    def import_game_season(self, path=None):
        st = self.state
        path = path or self.newest_season_file()
        if not path: raise ValueError('No Season save found. Play a Season in the game and save it first.')
        old = st.get('game_season') or {}
        if old.get('file') == path and old.get('saved') == os.path.getmtime(path):
            raise ValueError('That season is already in. Play or simulate a new Season in the game, save it, then import again.')
        full = self.full_season(path); rows = SR.read(path)
        if full: return self.take_season(path, rows, *full)
        games = SR.games(path)
        if len([g for g in games if not g['playoff']]) < 192:
            raise ValueError('That season is not finished yet: sim/play the whole regular season and the playoffs, then save.')
        champ_game = next((g for g in games if g['n'] == 198), None)
        if not champ_game: raise ValueError('The playoffs are not finished in that save yet.')
        me = st['team']
        # season slot -> team. The user's team plays in slot 0 when it is one of the 8 extra NFL teams.
        slot_team = {s: B.SLOT_TEAM[s] for s in range(24)}
        if me not in slot_team.values(): slot_team[0] = me
        season = st['season']
        results = {}
        for g in games:
            h, a = slot_team[g['home']], slot_team[g['away']]
            w = g['n'] // 12 if not g['playoff'] else (18 if g['n'] < 196 else 19 if g['n'] < 198 else 20)
            results[f'{w}:{h}:{a}'] = [g['hs'], g['as_']]
        champ = slot_team[champ_game['home']] if champ_game['hs'] > champ_game['as_'] else slot_team[champ_game['away']]
        return self.take_season(path, rows, season, results, champ)

    def take_season(self, path, rows, year, results, champ):
        st = self.state; me = st['team']; season = st['season']; games = results
        st['results'] = results
        # real player stats -> this season's stats bucket
        bucket = st.setdefault('stats', {})[str(season)] = {'regular': {}, 'team': {}, 'source': 'game'}
        for r in rows:
            k = str(r['id'])
            bucket['regular'][k] = {x: v for x, v in r.items() if x not in ('id', 'team')}
            bucket['team'][k] = r['team']
        st['phase'] = 'offseason'; st['champion'] = champ; st['week'] = 21
        st['game_season'] = dict(file=path, imported=str(datetime.datetime.now()), games=len(games), saved=os.path.getmtime(path))
        aw = self.season_awards()
        st['history'].append(dict(season=season, champion=champ, my_record=self.record(me), awards=aw, source='game'))
        st['log'].append(f"{season}: season imported from the game. Champion: {B.TEAM_NAME[champ]}." +
                         (f" MVP {aw['mvp']['name']} ({aw['mvp']['team']})." if aw.get('mvp') else ''))
        return dict(champion=champ, record=self.record(me), games=len(games), players=len(rows), awards=aw)

    # ---------------------------------------------------------------- offseason: aging, retirements, draft
    def start_offseason(self):
        st = self.state
        if st['phase'] != 'offseason': raise ValueError('The offseason opens after the championship.')
        rng = random.Random()
        teams, fa = self.league()
        # retirements (decided now, applied when the offseason is finished)
        retire = []
        for t, v in teams.items():
            for p in v['players']:
                age = p['age']
                ch = 0.0 if age < 31 else 0.08 if age < 33 else 0.3 if age < 35 else 0.65
                if p['pos'] in ('K', 'P'): ch = 0.0 if age < 37 else 0.4
                if p['ovr'] < 55 and age >= 30: ch += 0.25
                if rng.random() < ch: retire.append(dict(id=p['id'], name=p['name'], pos=p['pos'], age=age, team=t, ovr=p['ovr']))
        # draft order: worst record first, champion last
        s = self.standings()
        played = lambda t: s[t]['w'] + s[t]['l'] + s[t]['t'] > 0      # teams that sat the game season out pick mid-round
        order = sorted(B.TEAM_NAME, key=lambda t: (s[t]['pct'] if played(t) else 0.5, s[t]['pf'] - s[t]['pa']))
        if st.get('champion') in order: order.remove(st['champion']); order.append(st['champion'])
        picks = [dict(round=r + 1, pick=r * 32 + k + 1, team=t, player=None) for r in range(DRAFT_ROUNDS) for k, t in enumerate(order)]
        # draft class
        n = len(picks) + 24
        posbag = [p for p, w in POS_SHARE.items() for _ in range(w)]
        prospects = []
        used = set()
        for k in range(n):
            pos = rng.choice(posbag)
            while True:
                nm = f'{rng.choice(FIRST)} {rng.choice(LAST)}'
                if nm not in used: used.add(nm); break
            grade = max(48, min(84, int(rng.gauss(74 - k * 0.11, 4.5))))
            prospects.append(dict(pid=k, name=nm, pos=pos, ovr=grade, college=rng.choice(COLLEGES),
                                  age=21 + (1 if rng.random() < 0.5 else 0), drafted_by=None))
        prospects.sort(key=lambda p: -p['ovr'])
        st['draft'] = dict(order=picks, prospects=prospects, retire=retire, current=0, year=st['season'] + 1)
        st['phase'] = 'draft'
        st['log'].append(f"{st['season']}: offseason - {len(retire)} players retire; the {st['season'] + 1} draft is open.")
        self.cpu_picks()
        return st['draft']

    def team_need(self, team, teams):
        best = {}
        for p in teams[team]['players']: best.setdefault(p['pos'], []).append(p['ovr'])
        return {pos: (sorted(v, reverse=True)[0] if v else 40) for pos, v in best.items()}

    def cpu_picks(self):
        st = self.state; D = st['draft']; teams = None
        while D['current'] < len(D['order']):
            pick = D['order'][D['current']]
            if pick['team'] == st['team']: return
            teams = teams or self.league()[0]
            need = self.team_need(pick['team'], teams)
            avail = [p for p in D['prospects'] if p['drafted_by'] is None]
            best = max(avail, key=lambda p: p['ovr'] + (8 if p['ovr'] > need.get(p['pos'], 40) else 0) - (6 if p['pos'] in ('K', 'P') else 0))
            self.make_pick(best['pid'])

    def make_pick(self, pid):
        st = self.state; D = st['draft']
        if D['current'] >= len(D['order']): raise ValueError('The draft is over.')
        p = next(x for x in D['prospects'] if x['pid'] == pid)
        if p['drafted_by']: raise ValueError(f"{p['name']} is already drafted.")
        pick = D['order'][D['current']]
        p['drafted_by'] = pick['team']; pick['player'] = pid; D['current'] += 1
        return pick

    def user_pick(self, pid):
        D = self.state['draft']
        if D['order'][D['current']]['team'] != self.state['team']: raise ValueError('It is not your pick.')
        pick = self.make_pick(pid); self.cpu_picks(); return pick

    def auto_pick_mine(self):
        D = self.state['draft']; teams = self.league()[0]
        need = self.team_need(self.state['team'], teams)
        avail = [p for p in D['prospects'] if p['drafted_by'] is None]
        best = max(avail, key=lambda p: p['ovr'] + (8 if p['ovr'] > need.get(p['pos'], 40) else 0))
        return self.user_pick(best['pid'])

    def finish_offseason(self):
        """Write aging, retirements and the draft into the game roster (one backup), then open the next season."""
        st = self.state; D = st.get('draft')
        if st['phase'] != 'draft' or not D: raise ValueError('Start the offseason first.')
        if D['current'] < len(D['order']): raise ValueError('Finish the draft first.')
        rng = random.Random()
        R = self.load_roster(); W = PoolWriter(R)
        report = dict(retired=[], signed=[], drafted=[], aged=[])
        # template ratings per position = league average (gives sane values for every rating byte)
        tmpl = {}
        for slot in list(B.SLOT_TEAM) + B.FA_SLOTS:
            for i in R.team_players(slot):
                p = R.player(i); tmpl.setdefault(p['pos'], []).append(p['r'])
        tmpl = {pos: {k: sum(r[k] for r in rs) / len(rs) for k in B.RAT} for pos, rs in tmpl.items() if rs}

        def fa_list():
            out = []
            for slot in B.FA_SLOTS:
                for i in R.team_players(slot):
                    p = R.player(i); p['ovr'] = B.overall(p); p['slot'] = slot
                    if p['pos'] != '?': out.append(p)
            return out

        def write_new_player(i, name, pos, ovr, college, age, rookie=True):
            a = R.rec(i); first, _, last = name.partition(' ')
            W.put(a + 4, first); W.put(a + 0, last)
            for so in range(0x118, 0x14C, 4):
                W.put(a + so, college if so == 0x11C else '', 'bio')
            R.d[a + 52] = B.POS.index(pos)
            t = tmpl.get(pos) or tmpl['WR']
            w = B.W.get(pos, {})
            cur = sum(t[k] * v for k, v in w.items()) or 60
            scale = ovr / cur if cur else 1.0
            for k in B.RAT:
                base = t[k] * (scale if k in w else 1.0)
                R.set_rating(i, k, base + rng.gauss(0, 3))
            R.set_years_pro(i, 0 if rookie else max(0, age - 22))
            R.d[a + 18] &= ~0x06 & 0xFF          # not a star

        # 1) aging for everyone (as v3)
        for slot in list(B.SLOT_TEAM) + B.FA_SLOTS:
            for i in R.team_players(slot):
                p = R.player(i)
                if not p['name'].strip(): continue
                age = B.age_of(p)
                base = 3.0 if age <= 23 else 2.0 if age <= 25 else 1.0 if age <= 27 else 0.0 if age <= 29 else \
                    -1.5 if age <= 31 else -3.0 if age <= 33 else -4.5
                before = B.overall(p)
                for k in B.RAT:
                    v = p['r'][k]
                    if v <= 15: continue
                    phys = k in ('spd', 'agl', 'jmp', 'stm', 'str')
                    delta = base + rng.gauss(0, 1.6)
                    if phys and base < 0: delta *= 1.3
                    if not phys and base < 0: delta *= 0.6
                    R.set_rating(i, k, v + delta)
                R.set_years_pro(i, p['yp'] + 1)
                if slot in B.SLOT_TEAM and B.SLOT_TEAM[slot] == st['team']:
                    report['aged'].append(dict(name=p['name'], pos=p['pos'], age=age + 1, before=before, after=B.overall(R.player(i))))
        slot_of = {v: k for k, v in B.SLOT_TEAM.items()}
        # 2) retirements: the team signs the best free agent at that position; the retiree's record becomes a new free agent
        for r in D['retire']:
            slot = slot_of[r['team']]
            if r['id'] not in R.team_players(slot): continue
            cands = [p for p in fa_list() if p['pos'] == r['pos']]
            if not cands: continue
            rep = max(cands, key=lambda p: p['ovr'])
            R.swap(slot, r['id'], rep['slot'], rep['id'])
            report['retired'].append(r); report['signed'].append(dict(team=r['team'], name=rep['name'], pos=rep['pos'], ovr=rep['ovr']))
            nm = f'{rng.choice(FIRST)} {rng.choice(LAST)}'
            write_new_player(r['id'], nm, r['pos'], max(45, min(62, int(rng.gauss(55, 4)))), rng.choice(COLLEGES), 23, rookie=True)
        # 3) the draft: each rookie is written into a free-agent record of his position, then replaces his team's
        #    weakest player at that position (who becomes a free agent)
        for pick in D['order']:
            p = next(x for x in D['prospects'] if x['pid'] == pick['player'])
            slot = slot_of[pick['team']]
            cands = sorted([x for x in fa_list() if x['pos'] == p['pos']], key=lambda x: x['ovr'])
            if not cands:
                cands = sorted(fa_list(), key=lambda x: x['ovr'])
            rec = cands[0]
            write_new_player(rec['id'], p['name'], p['pos'], p['ovr'], p['college'], p['age'])
            mine = [R.player(i) for i in R.team_players(slot)]
            same = [x for x in mine if x['pos'] == p['pos']]
            if not same:   # e.g. a 3-4 team with no OLB listed: replace the weakest player of the same group
                grp = B.GROUP.get(p['pos'], p['pos'])
                same = [x for x in mine if B.GROUP.get(x['pos'], x['pos']) == grp]
            if not same: continue
            for x in same: x['ovr'] = B.overall(x)
            worst = min(same, key=lambda x: x['ovr'])
            R.swap(slot, worst['id'], rec['slot'], rec['id'])
            report['drafted'].append(dict(team=pick['team'], round=pick['round'], pick=pick['pick'], name=p['name'],
                                          pos=p['pos'], ovr=p['ovr'], replaced=worst['name']))
        # 4) the game can only handle 13 star players per team: keep at most 11
        for slot in list(B.SLOT_TEAM):
            stars = [i for i in R.team_players(slot) if (R.d[R.rec(i) + 18] >> 1) & 3]
            if len(stars) > 11:
                stars.sort(key=lambda i: -B.overall(R.player(i)))
                for i in stars[11:]: R.d[R.rec(i) + 18] &= ~0x06 & 0xFF
        R.save('offseason')
        # 5) next season
        st['season'] += 1
        rank = {}; s = self.standings()
        for dv, ts in B.DIVS.items():
            for n, t in enumerate(self.order(ts, s)): rank[t] = n
        st.update(phase='regular', week=0, results={}, playoffs=None, champion=None, draft=None,
                  schedule=B.make_schedule(st['season'], rank, rng))
        st.setdefault('drafts', {})[str(st['season'])] = report['drafted']
        st['last_offseason'] = sorted(report['aged'], key=lambda c: c['after'] - c['before'])
        st['last_report'] = report
        st['log'].append(f"{st['season']}: new season. {len(report['retired'])} retired, {len(report['drafted'])} rookies drafted "
                         f"(written to the game roster). Start a NEW Season in the game.")
        return report

    def view(self):
        v = super().view()
        if self.state:
            v['draft'] = self.state.get('draft'); v['last_report'] = self.state.get('last_report')
            v['season_file'] = self.newest_season_file(); v['game_season'] = self.state.get('game_season')
            v['drafts'] = self.state.get('drafts', {})
            if self.state['phase'] == 'draft': v['week_label'] = 'Offseason'
        return v


class Handler4(B.Handler):
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ('/', '/index.html'):
            return self.send(200, open(os.path.join(HERE, 'franchise_ui_v3.html'), 'rb').read(), 'text/html; charset=utf-8')
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path not in ('/api/import', '/api/offseason_start', '/api/draft_pick', '/api/draft_auto', '/api/offseason_finish'):
            return super().do_POST()
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        F = self.F
        try:
            with F.lock:
                if u.path == '/api/import':
                    r = F.import_game_season(); F.save(); return self.send(200, dict(ok=True, **r))
                if u.path == '/api/offseason_start':
                    F.start_offseason(); F.save(); return self.send(200, F.view())
                if u.path == '/api/draft_pick':
                    F.user_pick(int(body['pid'])); F.save(); return self.send(200, F.view())
                if u.path == '/api/draft_auto':
                    F.auto_pick_mine(); F.save(); return self.send(200, F.view())
                if u.path == '/api/offseason_finish':
                    if B.game_running(): return self.send(409, {'error': 'Close the game first - it has the roster open.'})
                    r = F.finish_offseason(); F.save(); return self.send(200, dict(ok=True, report=r))
        except Exception as e:
            self.send(400, {'error': f'{e}'})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--roster', default=B.DEFAULT_ROSTER); ap.add_argument('--save', default=B.DEFAULT_SAVE)
    ap.add_argument('--port', type=int, default=8728); ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    if not os.path.exists(a.roster):
        print('Roster not found:', a.roster); input('Press Enter'); return
    Handler4.F = Franchise4(a.roster, a.save)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Handler4)
    url = f'http://127.0.0.1:{a.port}/'
    print('NFL Prime Time 2027 Franchise running at', url)
    print('Roster:', a.roster); print('Franchise save:', a.save)
    print('Keep this window open while you use the franchise. Close it to quit.')
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


if __name__ == '__main__':
    main()
