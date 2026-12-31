import sys; sys.path.insert(0,'tools')
from rtlib import G
import numpy as np,struct,collections
for d in ('test/rt1','test/rt2'):
    g=G(d); C=collections.Counter()
    def name(p): 
        try: b=g.b(p,96)
        except Exception: return '?'
        s=''
        for i in range(0,96,2):
            c=b[i]<<8|b[i+1]
            if not c: break
            s+=chr(c) if c<127 else '?'
        return s
    M=[]
    for e in g.E:
        if e[0]=='P':
            m=int(e[2],16)
            try: nm=name(g.u(m)); k=(nm,m,g.u(m+0x60),g.u(m+124))
            except Exception: continue
            C[k]+=1
    print(d); 
    for k,v in C.items():
        if k[2]>1: print(v,k[0],hex(k[1]),'bones',k[2],'draws',k[3])
# one model's draws
