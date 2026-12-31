import sys,os,ctypes,collections; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from rtlib import G; import numpy as np
from PIL import Image
g=G('.'); u=g.u
def name(p):
    try: b=g.b(p,120); return b[:b.index(b'\0\0\0')+1].decode('utf-16-be','replace').rstrip('\0')
    except Exception: return '?'
def strips(ix):
    o=[];s=[]
    for v in ix.tolist():
        if v==0xffff: s=[]; continue
        s.append(v)
        if len(s)>2:
            a,b,c=s[-3:]
            if a!=b and b!=c and a!=c: o.append((a,b,c) if len(s)&1 else (b,a,c))
    return np.array(o,'i4').reshape(-1,3)
cache={}
def mesh(m):
    if m in cache: return cache[m]
    w=[u(m+4*k) for k in range(44)]; d=w[39]; kind=u(d+12); mp=w[34]; vc=u(mp+8); ns=u(mp+12)>>16
    st=[]; q=u(mp+16)
    for k in range(ns): st.append((u(q+8 if u(q)==0x40000000 or 1 else q) if 0 else 0,)); 
    # stream records: 0x40000000/0, 1, stride, bytes, start, end
    st=[]
    for k in range(ns): r=q+k*0x20 if u(q+k*0x20)==0 or 1 else q; st.append((u(q+k*28+4) if 0 else 0,))
    return None
def streams(mp):
    q=u(mp+16); out=[]; ns=u(mp+12)>>16; p=q-4 if u(q)!=0x40000000 and u(q+4)!=1 else q
    # find records (.., 1, stride, bytes, start, end)
    a=q-8
    while len(out)<ns and a<q+0x80:
        x=[u(a+4*k) for k in range(5)]
        if x[0]==1 and 0<x[1]<=64 and x[4]-x[3]==x[2] and 0xA0000000<=x[3]<0xC0000000: out.append((x[1],x[2],x[3])); a+=20
        else: a+=4
    return out
def load(m):
    if m in cache: return cache[m]
    w=[u(m+4*k) for k in range(44)]; d=w[39]; kind=u(d+12); mp=w[34]; vc=u(mp+8); st=streams(mp)
    if not st: cache[m]=None; return None
    s0=np.frombuffer(g.b(st[0][2],st[0][1]),'u1').reshape(-1,st[0][0])[:vc]
    if kind==0x2a23b9: pos=s0[:,:12].copy().view('>f4').astype('f4'); bi=bw=None
    else:
        c=g.f(d+16,3); s=g.f(d+32,3); pos=s0[:,:6].copy().view('>i2').astype('f4')/32767*s+c; q=s0 if st[0][0]==0x20 else np.frombuffer(g.b(st[1][2],st[1][1]),'u1').reshape(-1,st[1][0])[:vc] if len(st)>1 else None
        if q is not None and q.shape[1]>=0x18: bi=q[:,-8:-4]//3; bw=q[:,-4:]/255.
        else: bi=bw=None
    ix=np.frombuffer(g.b(w[43],w[42]*2),'>u2'); D=[[u(w[32]+48*i+4*k) for k in range(12)] for i in range(w[31])]
    cache[m]=dict(name=name(w[0]),pos=pos,bi=bi,bw=bw,ix=ix,D=D,nb=w[24],T=[strips(ix[r[1]:r[1]+r[2]]) for r in D]); return cache[m]
def world(M,pal,only=None):
    P=g.f(pal,M['nb']*12).reshape(-1,3,4); v=np.c_[M['pos'],np.ones(len(M['pos']))]; out=np.zeros((len(v),3),'f4')
    if M['bi'] is None: return v@P[0].T.astype('f8')
    for i,r in enumerate(M['D']):
        if only is not None and i not in only: continue
        s=slice(r[5],r[5]+r[6]); b=M['bi'][s].astype(int); wt=M['bw'][s]
        if r[7]:
            c=u(r[7])&0xff; pp=u(r[7]+4); L=np.array([u(pp+4*k) for k in range(c)]); b=L[np.minimum(b,c-1)]
        b=np.minimum(b,len(P)-1); z=np.zeros((len(b),3))
        for k in range(4): z+=wt[:,k:k+1]*np.einsum('nij,nj->ni',P[b[:,k]],v[s])
        out[s]=z
    return out
if __name__=='__main__':
    VP=[np.array([float(x) for x in e[4:20]]).reshape(4,4) for e in g.E if e[0]=='V' and int(e[2],16)==0][0]
    im=Image.open('shot.bmp').convert('RGB'); w,h=im.size; k=int(h*16/9); im=im.crop(((w-k)//2,0,(w+k)//2,h)); W,H=1280,720; im=im.resize((W,H),Image.LANCZOS)
    L=ctypes.CDLL('/tmp/sc/ras.so'); z=np.zeros((H,W),'f4'); o=np.full((H,W),-1,'i4'); nr=np.full((H,W),-1,'f4'); names=[]; tot=0; AT=[]; base=0
    for e in g.E:
        if e[0]!='P': continue
        M=load(int(e[2],16))
        if not M or M['name'].startswith('crowd') or 'Day' in M['name']: continue
        X=world(M,int(e[1],16)); T=np.concatenate(M['T']) if M['T'] else np.zeros((0,3),'i4')
        if M['name']=='player': T=np.concatenate([M['T'][i] for i in (0,6,7,23,24,26,42,43) if i<len(M['T'])])
        if not len(T): continue
        c=np.c_[X,np.ones(len(X))]@VP.T; a=c[T][:,:,[0,1,2,3]].astype('f4').copy(order='C'); ids=np.full(len(T),len(names),'i4'); names.append(M['name']); zz=z.copy()
        L.ras(a.ctypes.data_as(ctypes.c_void_p),ids.ctypes.data_as(ctypes.c_void_p),ctypes.c_long(len(T)),W,H,z.ctypes.data_as(ctypes.c_void_p),o.ctypes.data_as(ctypes.c_void_p),nr.ctypes.data_as(ctypes.c_void_p)); tot+=len(T)
    print('objects',len(names),'triangles',tot,'covered',(o>=0).mean().round(3)); cnt=np.bincount(o[o>=0],minlength=len(names)); print([(names[i],int(cnt[i])) for i in np.argsort(-cnt)[:16]])
    rng=np.random.default_rng(3); C=rng.integers(40,255,(len(names)+1,3)); a=np.asarray(im).astype('f4'); q=C[o]; q[o<0]=0; mix=np.where((o>=0)[...,None],a*.45+q*.55,a); Image.fromarray(np.concatenate([a,mix],0).astype('u1')).save('../rb.jpg',quality=88)
