# teamcity.py [--write]: shows each team's city in the roster; --write points Patriots, Vikings, Titans at New England, Minnesota, Tennessee
import struct,sys,shutil,os
p='bin/saves/B13EBABEBABEBABE/54540807/00000001/Roster.ROS/Roster.ROS'
b=bytearray(open(p,'rb').read()); u=lambda o:struct.unpack('>I',b[o:o+4])[0]; ptr=lambda o:o+u(o)-1
def w(o):
    s=''
    while 0<=o<len(b)-1:
        c=b[o]<<8|b[o+1]; o+=2
        if not c or len(s)>40: break
        s+=chr(c) if c<128 else '?'
    return s
CB,CN=0x1ee438,0xd4; TB,TN,TS=0xb8078,40,0x180
city={CB+i*0x78:w(ptr(CB+i*0x78)) for i in range(CN)}
if __name__=='__main__':
    import collections
    F=collections.Counter()
    for t in range(TN):
        for k in range(0,TS,4):
            if ptr(TB+t*TS+k) in city: F[k]+=1
    print(F)
    for t in range(TN):
        o=TB+t*TS; s=[w(ptr(o+k)) for k in range(0,0x40,4)]; print(t,[x for x in s if x and x.isprintable() and len(x)>1][:5],{hex(k):city[ptr(o+k)] for k in F if ptr(o+k) in city})
W={'Eagles':'Philadelphia','Jets':'New York','Bears':'Chicago','Panthers':'Carolina','Broncos':'Denver','Dolphins':'Miami','Commanders':'Washington','Lions':'Detroit','Cowboys':'Dallas','Packers':'Green Bay','Steelers':'Pittsburgh','Giants':'New York','Rams':'Los Angeles','Patriots':'New Brunswick','Browns':'Cleveland','Chiefs':'Kansas City (MO)','Raiders':'Las Vegas','Texans':'Houston','Seahawks':'Seattle','Cardinals':'Arizona','49ers':'San Francisco','Buccaneers':'Tampa Bay','Falcons':'Atlanta','Vikings':'Bloomington','Bills':'Buffalo','Ravens':'Baltimore','Bengals':'Cincinnati','Colts':'Indianapolis','Jaguars':'Jacksonville','Titans':'Fairbanks','Chargers':'Los Angeles','Saints':'New Orleans'}
if __name__=='__main__' and '--write' in sys.argv:
    rev={c:a for a,c in reversed(list(city.items()))}; n=0
    for t in range(TN):
        o=TB+t*TS; nm=w(ptr(o+0xa8))
        if nm in W:
            to=rev[W[nm]]; struct.pack_into('>i',b,o+0xb4,to-(o+0xb4)+1); assert ptr(o+0xb4)==to; n+=1
    open(p,'wb').write(b); print('teams set',n)
