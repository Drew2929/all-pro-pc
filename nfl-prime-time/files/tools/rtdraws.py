import sys; sys.path.insert(0,'tools')
from rtlib import G
import numpy as np,struct
g=G('test/rt2')
ms=[int(e[2],16) for e in g.E if e[0]=='P']; ms=[m for m in ms if g.u(m+0x60)==52]; ms=list(dict.fromkeys(ms))
H=[np.array(struct.unpack('>44I',g.b(m,176)),dtype='u4') for m in ms]
H=np.array(H); print('header words that differ:',[k for k in range(44) if len(set(H[:,k]))>1])
R=np.array([np.frombuffer(g.b(g.u(m+128),124*48),'>u4').reshape(124,12) for m in ms])
print('draw words differing across players per col:',[(k,int((np.ptp(R[:,:,k].astype('i8'),axis=0)>0).sum())) for k in range(12)])
r=R[0]
m=ms[0]; mesh=g.u(m+34*4); decl=g.u(m+39*4)
c=g.f(decl+16,3); z=g.f(decl+32,3)
nm=g.u(m+33*4); print('meshes',nm, 'material tbl words', [hex(x) for x in H[0]])
st=g.u(mesh+16)
for s in range(nm):
    pass
q=st-8; off=q; S=[]
while off<q+0x80 and len(S)<g.u(mesh+12)>>16:
    x=struct.unpack('>5I',g.b(off,20))
    if x[0]==1 and 0<x[1]<=64 and x[4]-x[3]==x[2]: S.append(x); off+=20
    else: off+=4
print(S)
n=g.u(mesh+8); V=np.frombuffer(g.b(S[0][3],n*S[0][1]),'>i2').reshape(n,-1)[:,:3]/32767*z+c
for i in range(124):
    a=V[r[i][5]:r[i][5]+r[i][6]]
    print(i,'cnt',r[i][2],'v',r[i][5],r[i][6],'mat',r[i][8],'w',[int(r[i][k]) for k in (0,3,4,9,10,11)],'y %.0f..%.0f x %.0f..%.0f'%(a[:,1].min(),a[:,1].max(),a[:,0].min(),a[:,0].max()))
