"""NFL Prime Time "around the league" ticker (v1, Nov 6).
Run by the NFL PRIME TIME 2027 launcher every time the game starts. Writes PrimeTimeTicker.fxh (shown by
ReShade's PrimeTimeTicker.fx, F10) with a realistic Sunday slate: some games FINAL, some in progress
(quarter + clock), some still to kick off. If a franchise exists (Documents\\apf2k8\\franchise\\franchise_v1.json)
its current week's real matchups and records are used and your own game is left out; otherwise a random
16-game slate. Scores are simulated (good teams usually win). Python standard library only.
usage: python ticker_live_v1.py [extra .fxh path ...]
"""
import datetime, json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ticker_text_v1  # noqa: E402

TICKER_FILES = [p for p in os.environ.get('APF_TICKER_FILES', os.path.join(HERE, 'PrimeTimeTicker.fxh')).split(os.pathsep) if p]
SAVE = os.path.join(os.path.expanduser('~'), 'Documents', 'apf2k8', 'franchise', 'franchise_v1.json')
TEAMS = ['ARI', 'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'CLE', 'DAL', 'DEN', 'DET', 'GB', 'HOU', 'IND',
         'JAX', 'KC', 'LV', 'LAC', 'LAR', 'MIA', 'MIN', 'NE', 'NO', 'NYG', 'NYJ', 'PHI', 'PIT', 'SF', 'SEA',
         'TB', 'TEN', 'WAS']
# rough 2026 pecking order (used only when no franchise / roster strength is available)
POWER = dict(KC=8, BUF=8, BAL=8, PHI=8, DET=8, SF=6, CIN=6, GB=6, LAR=5, HOU=5, MIN=5, PIT=4, LAC=4, TB=4,
             DEN=4, WAS=4, SEA=3, DAL=3, MIA=2, ATL=2, ARI=2, CHI=2, IND=1, JAX=1, NO=0, NYJ=0, LV=-1, NE=0,
             CAR=-1, NYG=-2, TEN=-2, CLE=-2)
CLOCK_SLOTS = ['1:00 ET', '1:00 ET', '4:05 ET', '4:25 ET', '8:20 ET']


def score_line(rng, edge, quarters_played, minutes_left_in_q):
    """Points for (away, home) after the given game time; edge > 0 favours home."""
    frac = min(1.0, (quarters_played + (15 - minutes_left_in_q) / 15.0) / 4.0)
    def pts(bias):
        exp = (21.5 + bias) * frac
        tds = sum(1 for _ in range(10) if rng.random() < exp * 0.7 / 7 / 10)
        fgs = sum(1 for _ in range(6) if rng.random() < exp * 0.3 / 3 / 6)
        return tds * 7 + fgs * 3 - (1 if tds and rng.random() < 0.05 else 0)
    return pts(-edge / 2), pts(edge / 2 + 1.2)


def main():
    rng = random.Random()
    games, records, mine = None, {}, None
    try:
        st = json.load(open(SAVE))
        if st.get('phase') in ('regular', 'playoffs'):
            w = st['week']
            if w < 18:
                games = [tuple(g) for g in st['schedule'][w]]
            else:
                games = [tuple(g[:2]) for g in (st.get('playoffs') or {}).get('rounds', {}).get(str(w), [])]
            # records from results
            rec = {t: [0, 0, 0] for t in TEAMS}
            for k, (hs, as_) in st['results'].items():
                wk, h, a = k.split(':')
                if int(wk) >= 18: continue
                if hs > as_: rec[h][0] += 1; rec[a][1] += 1
                elif as_ > hs: rec[a][0] += 1; rec[h][1] += 1
                else: rec[h][2] += 1; rec[a][2] += 1
            records = {t: f'{v[0]}-{v[1]}' + (f'-{v[2]}' if v[2] else '') for t, v in rec.items()}
            me = st['team']
            mine = next((g for g in games if me in g), None)
            games = [g for g in games if me not in g]
            week_label = f"WEEK {w + 1}" if w < 18 else {18: 'WILD CARD', 19: 'DIVISIONAL',
                                                          20: 'CONFERENCE CHAMPIONSHIPS', 21: 'SUPER BOWL'}[w]
            season = st['season']
    except Exception:
        games = None
    if not games:
        t = TEAMS[:]; rng.shuffle(t)
        games = [(t[i], t[i + 1]) for i in range(0, 32, 2)]  # (home, away)
        week_label = f'WEEK {rng.randint(3, 15)}'
        season = 2026
    parts = [f'NFL PRIME TIME {season}  -  {week_label} AROUND THE LEAGUE']
    if mine:
        h, a = mine
        parts.append(f"ON NOW: {a} ({records.get(a, '')}) AT {h} ({records.get(h, '')})")
    finals, live, later = [], [], []
    n = len(games)
    for i, (h, a) in enumerate(games):
        edge = POWER.get(h, 0) - POWER.get(a, 0)
        r = rng.random()
        if n > 4 and r < 0.40 or n <= 4 and i < n // 2:
            as_, hs = score_line(rng, edge, 4, 0)
            if as_ == hs: hs += 3 if rng.random() < 0.55 else 0; as_ += 3 if hs == as_ else 0
            ot = '/OT' if rng.random() < 0.06 else ''
            finals.append(f'{a} {as_}  {h} {hs}  FINAL{ot}')
        elif r < 0.80:
            q = rng.randint(1, 4); m = rng.randint(0, 14); s = rng.randint(0, 59)
            as_, hs = score_line(rng, edge, q - 1, m)
            qn = {1: '1ST', 2: '2ND', 3: '3RD', 4: '4TH'}[q]
            if q == 2 and m == 0 and s < 10: tag = 'HALFTIME'
            else: tag = f'{qn} {m}:{s:02d}'
            poss = h if rng.random() < 0.5 else a
            redzone = '  RZ' if rng.random() < 0.15 else ''
            live.append(f'{a} {as_}  {h} {hs}  {tag}  ({poss} BALL{redzone})')
        else:
            later.append(f'{a} AT {h}  {rng.choice(CLOCK_SLOTS[2:])}')
    if live: parts.append('LIVE: ' + '   |   '.join(live))
    if finals: parts.append('FINALS: ' + '   |   '.join(finals))
    if later: parts.append('LATER: ' + '   |   '.join(later))
    if records:
        top = sorted(records.items(), key=lambda kv: -int(kv[1].split('-')[0]))[:6]
        parts.append('BEST RECORDS: ' + '   |   '.join(f'{t} {r}' for t, r in top))
    text = '   *   '.join(parts) + '   *   '
    paths = [p for p in TICKER_FILES + sys.argv[1:] if os.path.isdir(os.path.dirname(p) or '.')]
    ticker_text_v1.write(text, paths)
    print(text)


if __name__ == '__main__':
    main()
