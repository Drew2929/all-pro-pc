"""Cap-aware free agency for the franchise (builds on contracts.py). Each offseason some players hit
free agency (expiring deals); teams sign the best fits they can afford for positions of need, within
the salary cap. Standalone test runs a FA period off the live roster + a veteran FA class and prints
the signings, verifying every team stays under the cap.
"""
import random
import prime_time_franchise_v3 as B
import prime_time_franchise_v4 as V
import contracts as C

STARTERS = {'QB':1,'HB':2,'FB':1,'WR':3,'TE':1,'T':2,'G':2,'C':1,'DE':2,'DT':2,'OLB':2,'ILB':2,'CB':3,'FS':1,'SS':1,'K':1,'P':1}

def team_need(players):
    """A score per position: higher = weaker there (bigger need). Based on the starters' average overall."""
    by={}
    for p in players:
        if p['pos']!='?': by.setdefault(p['pos'],[]).append(p['ovr'])
    need={}
    for pos,n in STARTERS.items():
        top=sorted(by.get(pos,[]),reverse=True)[:n]
        avg=sum(top)/len(top) if top else 45
        need[pos]=max(0.0, 74-avg)   # below a 74 starter = need
    return need

def main():
    rng=random.Random(7)
    fr=B.Franchise(B.DEFAULT_ROSTER,B.DEFAULT_SAVE)
    teams,fa=fr.league()
    cap=C.build_contracts(teams)
    # free-agent class: the game's FA pool + a generated veteran class
    pool=[dict(name=p['name'],pos=p['pos'],ovr=p['ovr'],age=p['age']) for p in fa if p['pos']!='?']
    posbag=[p for p,w in V.POS_SHARE.items() for _ in range(w)]
    for _ in range(120):
        pos=rng.choice(posbag); ovr=max(60,min(86,int(rng.gauss(71,6)))); age=rng.randint(26,34)
        pool.append(dict(name=f"{rng.choice(V.FIRST)} {rng.choice(V.LAST)}",pos=pos,ovr=ovr,age=age))
    pool.sort(key=lambda p:-p['ovr'])
    needs={ab:team_need(teams[ab]['players']) for ab in teams}
    signings=[]
    for p in pool:   # best players sign first
        sal=C.salary_for(p['ovr'],p['pos'],p['age'],rng)
        # which team wants him most and can pay: need at his pos * fit, must have cap space
        best=None;bestscore=-1
        for ab in teams:
            space=cap[ab]['space']
            nd=needs[ab].get(p['pos'],0)
            if space>=sal and nd>1.0:
                score=nd+ (p['ovr']-70)*0.1
                if score>bestscore: bestscore=score; best=ab
        if best:
            cap[best]['space']=round(cap[best]['space']-sal,1)
            needs[best][p['pos']]=max(0.0,needs[best][p['pos']]-6)   # need largely filled by a starter
            signings.append((best,p['pos'],p['name'],p['ovr'],p['age'],sal))
    print(f"=== FREE AGENCY: {len(signings)} signings (pool {len(pool)}) ===")
    for ab,pos,name,ovr,age,sal in signings[:24]:
        print(f"  {ab:4} signs {pos:4} {name:22} {ovr} age{age}  ${sal:5.1f}M")
    print("\n=== cap after FA (any team over?) ===")
    over=[ab for ab in teams if cap[ab]['space']<0]
    print("teams over cap:",over or "none")
    print("sample remaining space:", {ab:cap[ab]['space'] for ab in list(teams)[:6]})
if __name__=='__main__': main()
