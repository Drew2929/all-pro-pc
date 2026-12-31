"""Approximate historical rosters 2002-2026 (Drew: "rosters from 2002 all the way to 2026",
real-ish). 2026 is left alone (already the real roster). For each earlier year, every player
record keeps its POSITION (so the game's roster shape stays valid) but gets a REAL NFL name
drawn from the ESPN pool (Pictures/AFC/roster.json, 2567 real names), an era-varied rating by
team strength + depth, and an age. Team strength drifts year to year so the 25 seasons feel
like a connected history. Writes bin/rosters-history/Roster-<year>.ROS; never touches the live
roster. A string-pool REPACK reclaims all old name space first so real names fit.
"""
import argparse, json, os, random, shutil, struct, collections
import prime_time_franchise_v3 as B
import prime_time_franchise_v4 as V
PROJ=os.path.dirname(os.path.dirname(B.SAVES))
OUT=os.path.join(PROJ,'bin','rosters-history')
ESPN=os.path.expanduser("~/mnt/AFC/roster.json")
POOL0,POOL1=V.POOL0,V.POOL1

def templates(R):
    t={}
    for slot in list(B.SLOT_TEAM)+B.FA_SLOTS:
        for i in R.team_players(slot):
            p=R.player(i)
            if p['pos']!='?': t.setdefault(p['pos'],[]).append(p['r'])
    return {pos:{k:sum(r[k] for r in rs)/len(rs) for k in B.RAT} for pos,rs in t.items() if rs}

def slen(d,p):
    j=p
    while j<len(d)-1 and d[j:j+2]!=b'\0\0': j+=2
    return j+2-p

class Repack:
    """Reclaim every current name string + the free bio blocks into one arena, then best-fit."""
    def __init__(self,R):
        self.R=R; d=R.d; self.free=[]
        seen=set()
        for i in range(R.np):
            a=R.rec(i)
            for off in (a,a+4):
                p=B._rel(d,off)
                if POOL0<=p<POOL1 and p not in seen:
                    seen.add(p); self.free.append([p,slen(d,p)])
        # bio blocks via a PoolWriter (its free-list is bios)
        W=V.PoolWriter(R)
        for p,n in W.free:
            if p not in seen: seen.add(p); self.free.append([p,n])
        self.free.sort(key=lambda b:b[1])
    def alloc(self,raw):
        for b in self.free:
            if b[1]>=len(raw):
                dst=b[0]; b[0]+=len(raw); b[1]-=len(raw)
                if b[1]<4: self.free.remove(b)
                self.free.sort(key=lambda x:x[1])
                return dst
        raise RuntimeError('pool full even after repack')
    def put(self,field,s):
        raw=s.encode('utf-16-be')+b'\0\0'; dst=self.alloc(raw)
        self.R.d[dst:dst+len(raw)]=raw
        struct.pack_into('>i',self.R.d,field,dst-field+1)

def write_player(R,RP,tmpl,rng,i,name,pos,ovr,num,age):
    a=R.rec(i); first,_,last=name.partition(' ')
    RP.put(a+4,first); RP.put(a+0,last or first)
    R.d[a+52]=B.POS.index(pos)
    t=tmpl.get(pos) or next(iter(tmpl.values())); w=B.W.get(pos,{})
    cur=sum(t[k]*v for k,v in w.items()) or 60; scale=ovr/cur if cur else 1.0
    for k in B.RAT:
        base=t[k]*(scale if k in w else 1.0); R.set_rating(i,k,base+rng.gauss(0,2.5))
    R.set_years_pro(i,max(0,min(18,age-22)))
    B._set_bits(R.d,a,B.JERSEY,num if num else rng.randint(1,99))
    R.d[a+18]&=~0x06&0xFF

def gen_year(year,strengths,namepool):
    dst=os.path.join(OUT,f'Roster-{year}.ROS'); shutil.copy2(B.DEFAULT_ROSTER,dst)
    R=B.RosterFile(dst); RP=Repack(R); tmpl=templates(R); rng=random.Random(year*7919)
    pools={gp:list(ns) for gp,ns in namepool.items()}
    for gp in pools: rng.shuffle(pools[gp])
    idx=collections.defaultdict(int); used=set()
    def nextname(pos):
        lst=pools.get(pos) or pools.get('WR') or []
        for _ in range(len(lst)):
            n=lst[idx[pos]%len(lst)]; idx[pos]+=1
            if n not in used: used.add(n); return n
        return lst[idx[pos]%len(lst)] if lst else 'Jon Doe'
    filled=0; sample=[]
    for slot,ab in B.SLOT_TEAM.items():
        ts=strengths[ab]
        recs=[i for i in R.team_players(slot) if R.player(i)['pos']!='?']
        bypos=collections.defaultdict(list)
        for i in recs: bypos[R.player(i)['pos']].append(i)
        rated=[]
        for pos,ids in bypos.items():
            for depth,i in enumerate(ids):
                tgt=max(46,min(99,(76 if depth==0 else 69 if depth==1 else 61)+ts*5+rng.gauss(0,3)))
                write_player(R,RP,tmpl,rng,i,nextname(pos),pos,int(round(tgt)),rng.randint(1,99),rng.randint(22,33))
                filled+=1; rated.append((i,int(round(tgt))))
                if ab=='KC' and depth==0 and pos in('QB','HB','WR','DE','CB'): sample.append((pos,R.player(i)['name'],int(round(tgt))))
        rated.sort(key=lambda x:-x[1])
        nstar=min(9,sum(1 for _,o in rated if o>=75)) or min(6,len(rated))
        for i,_ in rated[:nstar]: R.d[R.rec(i)+18]=(R.d[R.rec(i)+18]&~0x06)|0x02
    open(dst,'wb').write(R.d)
    return filled,sample

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--only',type=int,nargs='*'); a=ap.parse_args()
    os.makedirs(OUT,exist_ok=True)
    EP2GP={'QB':['QB'],'RB':['HB'],'FB':['FB'],'WR':['WR'],'TE':['TE'],'OT':['T'],'G':['G'],
           'C':['C'],'OL':['G','T'],'DE':['DE'],'DT':['DT'],'LB':['OLB','ILB'],'CB':['CB'],
           'S':['FS','SS'],'DB':['CB','FS'],'PK':['K'],'P':['P'],'LS':['C']}
    pool=collections.defaultdict(list)
    for p in json.load(open(ESPN)):
        if not p.get('name'): continue
        for gp in EP2GP.get(p['position'],[]): pool[gp].append(p['name'])
    pool=dict(pool)
    years=a.only or list(range(2002,2026))
    master=random.Random(20021226)
    cur={ab:master.gauss(0,1) for ab in B.SLOT_TEAM.values()}
    for y in range(2002,2027):
        for ab in cur: cur[ab]=0.78*cur[ab]+0.62*master.gauss(0,1)
        if y in years:
            f,s=gen_year(y,cur,pool)
            print(f"{y}: Roster-{y}.ROS  ({f} players)  KC starters sample: "+", ".join(f"{p} {n} {o}" for p,n,o in s))
    print("done",years)
if __name__=='__main__': main()
