"""Create-a-player for My Career (Drew: "add my nfl career"). Inserts a custom player (name, position,
team, overall, number) into the roster, replacing that team's weakest player at the position. Writes a
COPY by default (bin/rosters-history/Roster-mycareer.ROS); --install writes the live roster (backup first,
game closed). Reuses the roster-writing + string-pool repack from historical_rosters.py. This is the
foundation of My Career; the full mode (control one player, career stats, progression, contract) is the
in-engine capstone we build together.

    python create_player.py --name "My Player" --pos QB --team KC --ovr 70 --num 7 --age 22
"""
import argparse, os, random, shutil
import prime_time_franchise_v3 as B
import historical_rosters as H   # Repack, templates, write_player

PROJ=os.path.dirname(os.path.dirname(B.SAVES)); HIST=os.path.join(PROJ,'bin','rosters-history')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--name',default='My Player'); ap.add_argument('--pos',default='QB')
    ap.add_argument('--team',default='KC'); ap.add_argument('--ovr',type=int,default=70)
    ap.add_argument('--num',type=int,default=7); ap.add_argument('--age',type=int,default=22)
    ap.add_argument('--install',action='store_true'); a=ap.parse_args()
    os.makedirs(HIST,exist_ok=True)
    out=B.DEFAULT_ROSTER if a.install else os.path.join(HIST,'Roster-mycareer.ROS')
    if not a.install: shutil.copy2(B.DEFAULT_ROSTER,out)
    R=B.RosterFile(out); RP=H.Repack(R); tmpl=H.templates(R); rng=random.Random()
    slot=[k for k,v in B.SLOT_TEAM.items() if v==a.team][0]
    mine=[(i,B.overall(R.player(i))) for i in R.team_players(slot) if R.player(i)['pos']==a.pos]
    if not mine: raise SystemExit(f"{a.team} has no {a.pos} slot to take")
    worst=min(mine,key=lambda x:x[1])[0]; replaced=R.player(worst)['name']
    H.write_player(R,RP,tmpl,rng,worst,a.name,a.pos,a.ovr,a.num,a.age)
    if not a.install: open(out,'wb').write(R.d)
    # verify
    R2=B.RosterFile(out)
    print(f"created: {a.name}  {a.pos} #{a.num}  ovr {B.overall(R2.player(worst))}  age {a.age}  on {a.team} (replaced {replaced})")
    print(f"   roster: {'LIVE (installed)' if a.install else os.path.basename(out)+' (copy)'}")
    print(f"\n{a.team} QBs now:")
    for i in R2.team_players(slot):
        p=R2.player(i)
        if p['pos']==a.pos: print(f"   {p['pos']} {p['name']:22} #{p['num']} ovr~{B.overall(p)}")
if __name__=='__main__': main()
