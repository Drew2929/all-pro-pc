# kind4.py <roster/season file>...: players whose size kind (+0x10 bits 4-5) is 3, which the game's route table does not have
import struct,sys,collections
def go(p):
    b=open(p,'rb').read(); u=lambda o:struct.unpack_from('>I',b,o)[0]; best=None
    ptr=lambda o:o+u(o)-1
    def w(o):
        s=''
        while 0<=o<len(b)-1:
            c=b[o]<<8|b[o+1]; o+=2
            if not c or len(s)>30: break
            s+=chr(c) if c<128 else '?'
        return s
    for o in range(0,0x1000,4):
        n=u(o)
        if 1000<n<4097:
            q=ptr(o+4)
            if 0<q<len(b)-n*0x14C and b[q+0x34]<17 and b[q+0x14C+0x34]<17 and b[q+0x14C*9+0x34]<17: best=(o,n,q); break
    print(p[-60:],best)
    if not best: return
    o,n,q=best; C=collections.Counter(); W=[]; P=collections.defaultdict(collections.Counter)
    for i in range(n):
        r=q+i*0x14C
        if b[r+0x34]>=17: continue
        k=(u(r+0x10)>>4)&3; C[k]+=1; P[b[r+0x34]][k]+=1
        if k==3: W.append((w(ptr(r+4)),w(ptr(r)),b[r+0x34],hex(b[r+0x36])))
    print(C); print({k:dict(v) for k,v in sorted(P.items())}); print(len(W),W[:30])
for p in sys.argv[1:]: go(p)
