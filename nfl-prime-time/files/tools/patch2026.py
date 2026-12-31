# NFL Prime Time changes on top of Legacy Edition's source (run once on a fresh copy)
import re,sys,os
S=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','source','src')
def ed(f,*prs):
    p=os.path.join(S,f); t=open(p,encoding='utf-8',newline='').read()
    for a,b in prs:
        n=t.count(a); assert n==1,(f,a,n); t=t.replace(a,b)
    open(p,'w',encoding='utf-8',newline='').write(t); print('ok',f,len(prs))
ed('season_native.cpp',('kLastYear = 2020;','kLastYear = 2026;'),('int g_year = 2004;','int g_year = 2026;'),('std::to_string(kFirstYear + y)','std::to_string(kLastYear - y)'),('g_year = kFirstYear + int(index % kYears);','g_year = kLastYear - int(index % kYears);'))
ed('season_2004.h',('year > 2020)','year > 2026)'),('"Redskins", 4','"Commanders", 4'))
ed('season_sidecar.h',('s.year > 2020','s.year > 2026'))
ed('coach_gameplans.cpp',('u"Redskins", u"Broncos"','u"Commanders", u"Broncos"'),('{u"Redskins", {','{u"Commanders", {'))
ed('team_playbooks_data.inc',('{u"Redskins", ','{u"Commanders", '))
ed('team_commentary.h',('"Redskins"','"Commanders"'))
ed('broadcast_paint.cpp',('{"Redskins", ','{"Commanders", '),('"Oakland", "CA"','"Las Vegas", "NV"'),('"San Diego", "CA"','"Los Angeles", "CA"'),('"St. Louis", "MO"','"Los Angeles", "CA"'))
ed('all_pro_football_2k8_app.h',('SetTitle("All Pro Football 2K8: Legacy Edition  -  Early Access v0.8.0")','SetTitle("NFL Prime Time")'))
C='''Cardinals: Mike LaFleur
Falcons: Kevin Stefanski
Ravens: Jesse Minter
Bills: Joe Brady
Panthers: Dave Canales
Bears: Ben Johnson
Bengals: Zac Taylor
Browns: Todd Monken
Cowboys: Brian Schottenheimer
Broncos: Sean Payton
Lions: Dan Campbell
Packers: Matt LaFleur
Texans: DeMeco Ryans
Colts: Shane Steichen
Jaguars: Liam Coen
Chiefs: Andy Reid
Raiders: Klint Kubiak
Chargers: Jim Harbaugh
Rams: Sean McVay
Dolphins: Jeff Hafley
Vikings: Kevin O'Connell
Patriots: Mike Vrabel
Saints: Kellen Moore
Giants: John Harbaugh
Jets: Aaron Glenn
Eagles: Nick Sirianni
Steelers: Mike McCarthy
49ers: Kyle Shanahan
Seahawks: Mike Macdonald
Buccaneers: Todd Bowles
Titans: Robert Saleh
Commanders: Dan Quinn'''.split('\n'); assert len(C)==32
p=os.path.join(S,'roster_editor.cpp'); t=open(p,encoding='utf-8',newline='').read()
a=t.index('constexpr Coach2004 kCoaches2004[] = {'); z=t.index('};',a)
t=t[:a]+'// NFL Prime Time: the 2026 head coaches\nconstexpr Coach2004 kCoaches2004[] = {\n'+''.join('    {"%s", "%s", "%s"},\n'%(x.split(': ')[0],*x.split(': ')[1].split(' ',1)) for x in C)+t[z:]
open(p,'w',encoding='utf-8',newline='').write(t); print('ok coaches')
