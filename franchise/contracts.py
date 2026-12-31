"""Salary cap + contracts for the franchise (Drew: a 2K5-style franchise). The game roster has no
contract data, so contracts live in the franchise state (persisted beside the save). Salary is modeled
from overall, position and age; a cap per team drives free agency and re-signings. Standalone test
prints the league cap table and sample contracts off the live roster.
"""
import random
import prime_time_franchise_v3 as B

CAP = 255.0  # team salary cap, $M (modern NFL ballpark)
POS_MULT = {'QB':1.35,'DE':1.12,'WR':1.10,'CB':1.10,'T':1.06,'DT':1.00,'OLB':1.00,'ILB':0.90,
            'HB':0.88,'TE':0.88,'G':0.88,'FS':0.90,'SS':0.90,'C':0.84,'FB':0.55,'K':0.5,'P':0.45}

def salary_for(ovr, pos, age, rng=random):
    base = max(0.9, max(0.0, (ovr - 55) / 44.0) ** 2.4 * 42.0 + 0.9)   # ovr 55->~0.9M, 99->~43M
    s = base * POS_MULT.get(pos, 0.95)
    if age >= 31: s *= 0.9          # vets a touch cheaper unless elite
    if ovr >= 90: s *= 1.12         # stars command a premium
    if pos in ('K', 'P'): s = min(s, 6.0)   # specialists are never franchise money
    return round(max(0.9, s), 1)

def contract_years(age, ovr, rng):
    if age <= 25: return rng.randint(3, 5)
    if age <= 29: return rng.randint(2, 4)
    if age <= 32: return rng.randint(1, 3)
    return rng.randint(1, 2)

def build_contracts(teams, seed=2026):
    """teams: {ab: {'players':[...]}}. Returns {ab: {'players':[{name,pos,ovr,age,salary,years}], 'total':, 'space':}}."""
    rng = random.Random(seed); out = {}
    for ab, v in teams.items():
        rows = []; total = 0.0
        for p in v['players']:
            if p['pos'] == '?' or not p['name'].strip(): continue
            sal = salary_for(p['ovr'], p['pos'], p['age'], rng)
            yrs = contract_years(p['age'], p['ovr'], rng)
            rows.append(dict(name=p['name'], pos=p['pos'], ovr=p['ovr'], age=p['age'], salary=sal, years=yrs))
            total += sal
        # fit the roster under the cap: scale to a realistic near-cap target, keeping relative order.
        # depth gets pushed toward the veteran minimum; stars keep the lion's share.
        target = CAP * rng.uniform(0.86, 0.99)
        if total > 0:
            f = target / total
            for r in rows:
                r['salary'] = round(max(0.9, r['salary'] * f), 1)
        total = round(sum(r['salary'] for r in rows), 1)
        rows.sort(key=lambda r: -r['salary'])
        out[ab] = dict(players=rows, total=total, space=round(CAP - total, 1))
    return out

if __name__ == '__main__':
    fr = B.Franchise(B.DEFAULT_ROSTER, B.DEFAULT_SAVE)
    teams, fa = fr.league()
    cap = build_contracts(teams)
    print(f"=== LEAGUE CAP TABLE (cap ${CAP}M) ===")
    for ab in sorted(cap, key=lambda a: cap[a]['space']):
        c = cap[ab]; over = "OVER" if c['space'] < 0 else "ok"
        print(f"  {ab:4} used ${c['total']:6.1f}M  space ${c['space']:7.1f}M  {over}")
    print("\n=== KC top contracts ===")
    for r in cap['KC']['players'][:12]:
        print(f"  {r['pos']:4} {r['name']:22} {r['ovr']} age{r['age']}  ${r['salary']:5.1f}M x {r['years']}yr")
