# uniform colour setup (selectors + palettes) of the mod's roster -> his roster, team by team; crest numbers stay his
import sys,os,glob,struct
sys.path.insert(0,os.path.expanduser('~/mnt/h/PC Games/NFL PRIME TIME/apf2k8-rex/roster_tools'))
import ros_palette_v1 as P
dst=glob.glob('bin/saves/B13*/54540807/00000001/Roster.ROS/Roster.ROS')[0]; src=glob.glob('../legacy-edition/LE/bin/saves/B13*/54540807/00000001/Roster.ROS/Roster.ROS')[0]
d=bytearray(open(dst,'rb').read()); s=open(src,'rb').read(); open('test/Roster-before-colors.ROS','wb').write(d)
def nm(b,t):
    j=P.rel(b,P.team_info(b,t)['team']+0xA8); e=j
    while b[e:e+2]!=b'\0\0': e+=2
    return b[j:e].decode('utf-16-be')
S={nm(s,t):t for t in range(40)}; S['Commanders']=S['Redskins']; n=0; seen=set()
for t in range(40):
    k=nm(d,t)
    if k.startswith('*'): continue
    a,b=P.team_info(d,t),P.team_info(s,S[k])
    for bank in (0,1):
        for slot in range(14):
            x,y=P.rel(d,a['config']+bank*56+slot*4),P.rel(s,b['config']+bank*56+slot*4); assert x not in seen,(k,bank,slot); seen.add(x); keep=d[x]; d[x:x+8]=s[y:y+8]
            if slot==5: d[x]=keep
    for q in ('home','away'): assert a[q] not in seen; seen.add(a[q]); d[a[q]:a[q]+0x30]=s[b[q]:b[q]+0x30]
    n+=1
open(dst,'wb').write(d); print(n,'teams',len(d))
