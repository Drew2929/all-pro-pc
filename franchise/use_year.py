"""Switch the game's active roster to a historical year (2002-2025) built by historical_rosters.py,
or back to the real 2026 roster. The pristine 2026 roster is saved once as Roster-2026-REAL.ROS and
never regenerated, so your real roster is always recoverable.

    python use_year.py 2010     # play the 2010 roster
    python use_year.py 2026     # back to the real 2026 roster
    python use_year.py --status
Close the game first (it reads the roster at launch).
"""
import argparse, os, shutil, sys
import prime_time_franchise_v3 as B
PROJ=os.path.dirname(os.path.dirname(B.SAVES))
HIST=os.path.join(PROJ,'bin','rosters-history')
ACTIVE=B.DEFAULT_ROSTER
REAL=os.path.join(HIST,'Roster-2026-REAL.ROS')

def ensure_real():
    if not os.path.exists(REAL):
        os.makedirs(HIST,exist_ok=True); shutil.copy2(ACTIVE,REAL)
        print(f"saved pristine 2026 roster -> {os.path.basename(REAL)}")

def sample(path):
    R=B.RosterFile(path); slot=[k for k,v in B.SLOT_TEAM.items() if v=='KC'][0]
    qbs=[R.player(i) for i in R.team_players(slot) if R.player(i)['pos']=='QB']
    qbs.sort(key=lambda p:-B.overall(p))
    return f"KC QB1 = {qbs[0]['name']} ({B.overall(qbs[0])})" if qbs else 'KC QB1 = ?'

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('year',nargs='?'); ap.add_argument('--status',action='store_true')
    a=ap.parse_args(); ensure_real()
    if a.status or not a.year:
        print("active roster:",sample(ACTIVE)); print("real 2026 backup:",sample(REAL) if os.path.exists(REAL) else "none")
        yrs=sorted(f[7:11] for f in os.listdir(HIST) if f.startswith('Roster-20') and f[7:11].isdigit())
        print("years available:",", ".join(yrs)+", 2026(real)"); return
    y=a.year.strip()
    src=REAL if y=='2026' else os.path.join(HIST,f'Roster-{y}.ROS')
    if not os.path.exists(src): sys.exit(f"no roster for {y} (have 2002-2025 and 2026)")
    shutil.copy2(ACTIVE,os.path.join(HIST,'_last_active.ROS'))   # safety copy of whatever was loaded
    shutil.copy2(src,ACTIVE)
    print(f"loaded {y}: {sample(ACTIVE)}  -- start a season in the game")
if __name__=='__main__': main()
