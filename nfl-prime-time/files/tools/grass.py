# Madden's grass on the new field: the game's own field (lines, numbers, logos, end zones, HD grass) lies 3 cm deep, over it four shade layers and
# standing strips of Madden's grass blades. Writes bin/stadiums/Madden Grass/*.apfstr and the pictures. Needs madden-look/fld (made from his own games).
import sys,os,struct,json,random,ctypes
import numpy as np, xxhash
from PIL import Image
F='../madden-look/fld/'; O='bin/stadiums/Madden Grass'; P='bin/textures/packs/Madden Grass'; os.makedirs(O,exist_ok=True); os.makedirs(P,exist_ok=True)
STEP=float(sys.argv[1]) if len(sys.argv)>1 else 25.; DEEP=3.2; TILE=300.; FT=95.; X0,Z0=3560.,7180.
half=lambda x:struct.pack('>e',x)
def fnv1a(b):
    L=ctypes.CDLL('/tmp/sc/fnv.so'); L.f.restype=ctypes.c_uint64; return L.f(bytes(b),ctypes.c_long(len(b)))
def pic(name,im,W,H,fmt,seed_data,n):
    key='%016X'%xxhash.xxh3_64_intdigest(seed_data,fmt|W<<8|H<<24|1<<40); f=f'{P}/{key}_{name}.png'; im.resize((W*n,H*n),Image.LANCZOS).save(f)
    if n>1: open(f+'.hires','w').close()
def make(nm,js,out):
    b=bytearray(open(F+nm+'.p0','rb').read()); size=len(b); org=bytes(b); d=json.load(open(F+js+'.json'))['scenes'][0]; N={n['name']:n for n in d['nodes']}
    u=lambda o:struct.unpack('>I',bytes(b[o:o+4]))[0]; p=lambda o:o+u(o)-1
    def ptr(at,to): struct.pack_into('>i',b,at,to-at+1)
    TT=p(0x24); TH={u(TT+i*0xe0):TT+i*0xe0 for i in range(u(0x20))}; MM=p(0x38); nM=u(0x30)
    logo=TH[0xd9a9ede7]; bd=logo+0x6c+u(logo+0x6c)-1; room=0x160000; chalk=bytes(b[TH[0xc5e1cf64]:TH[0xc5e1cf64]+0xe0]); sq=bytes.fromhex(open('/tmp/sc/h256.txt').read()); assert len(sq)==0xe0
    b[bd:bd+room]=bytes(room); at=[bd]
    def take(n,al=0x1000): o=(at[0]+al-1)//al*al; at[0]=o+n; assert at[0]<=bd+room,'room'; return o
    def slot(k):
        o=take(0x21000); b[o:o+0x21000]=(b'NFLPRIMETIME'+bytes([k,k^0x5a,nT,7]))*(0x21000//16); return o,bytes(b[o:o+0x10000])
    nT=0
    # the league logo: smaller picture in the file, the sharp one comes from the pack
    o,s=slot(9); b[logo:logo+0xe0]=sq; struct.pack_into('>I',b,logo,0xd9a9ede7); ptr(logo+0x6c,o); pic('league_logo',Image.open('/tmp/sc/league.png'),256,256,20,s,4)
    # new pictures: table goes to a new place with five more
    cnt=u(0x20); nt=take((cnt+5)*0xe0,16); 
    for i in range(cnt):
        e=TT+i*0xe0; q=nt+i*0xe0; tgt=e+0x6c+u(e+0x6c)-1; b[q:q+0xe0]=b[e:e+0xe0]; ptr(q+0x6c,tgt)
    new=[]
    for k in range(5):
        q=nt+(cnt+k)*0xe0; o,s=slot(k); b[q:q+0xe0]=sq if k<4 else chalk; h=0x4e505430+k; struct.pack_into('>I',b,q,h); ptr(q+0x6c,o); new.append(h)
        if k<4: pic(f'shade{k}',Image.open(F+f'grass{k}b.png'),256,256,20,s,4)
        else: pic('standing',Image.open(F+'stand.png'),512,128,20,s,4)
    struct.pack_into('>I',b,0x20,cnt+5); ptr(0x24,nt)
    # new materials: the tick marks' material with the new pictures
    base=struct.unpack('>12I',b[N['B_ticks']['draw_record_offset']:][:48])[8]; nm_=take((nM+5)*40,16)
    for i in range(nM): q=nm_+i*40; blk=p(MM+i*40+32); b[q:q+40]=b[MM+i*40:MM+i*40+40]; ptr(q+32,blk)
    sb=p(MM+base*40+32)
    for k in range(5):
        q=nm_+(nM+k)*40; bl=take(0x100,16); b[bl:bl+0x100]=b[sb:sb+0x100]; w=[u(bl+j*4) for j in range(64)]; t=[j for j,x in enumerate(w) if x==0xb1eab279]; assert len(t)==1; struct.pack_into('>I',b,bl+t[0]*4,new[k]); fj=[j for j in range(24,32) if w[j]==0x3f19999a]; assert len(fj)==1; struct.pack_into('>f',b,bl+fj[0]*4,1.)
        b[q:q+40]=b[MM+base*40:MM+base*40+40]; struct.pack_into('>I',b,q,0x4e504d30+k); ptr(q+32,bl)
    struct.pack_into('>I',b,0x30,nM+5); ptr(0x38,nm_)
    # everything painted goes down
    for n in ('A_grass_color','B_ticks','C_chalk_lines','D_graphic_overlays'):
        m=N[n]['meshes'][0]; st=m['streams'][0]
        for k in range(m['vertex_count']): q=st['start']+k*st['stride']+4; struct.pack_into('>f',b,q,struct.unpack('>f',b[q:q+4])[0]-DEEP)
    m=N['F_detail']['meshes'][0]; st=m['streams'][0]
    for k in range(m['vertex_count']):
        q=st['start']+k*16; x,y,z=struct.unpack('>3f',b[q:q+12]); b[q+12:q+16]=half(x/TILE)+half(z/TILE)
    # layers and strips behind the overlays' own draws
    D=N['D_graphic_overlays']; m=D['meshes'][0]; st=m['streams'][0]; assert st['stride']==20; nD=D['offset']; nv0=m['vertex_count']; V=bytearray(b[st['start']:st['start']+nv0*20]); ni=u(nD+42*4); IX=list(struct.unpack('>%dH'%ni,bytes(b[D['index_offset']:D['index_offset']+2*ni]))); dc=D['draw_record_count']; R=[list(struct.unpack('>12I',b[D['draw_record_offset']+i*48:][:48])) for i in range(dc)]; nv=nv0
    def up(ix,vv): # +1 when a strip faces up like the grass
        a,c,e=[struct.unpack('>3f',bytes(vv[i*20:i*20+12])) for i in ix[:3]]; return (c[0]-a[0])*(e[2]-a[2])-(e[0]-a[0])*(c[2]-a[2])>0
    ga=N['A_grass_color']; gr=struct.unpack('>12I',b[ga['draw_record_offset']:][:48]); gs=ga['meshes'][0]['streams'][0]['start']; gi=struct.unpack('>3H',bytes(b[ga['index_offset']+gr[1]*2:][:6])); G=[struct.unpack('>3f',bytes(b[gs+i*20:gs+i*20+12])) for i in gi]; want=(G[1][0]-G[0][0])*(G[2][2]-G[0][2])-(G[2][0]-G[0][0])*(G[1][2]-G[0][2])>0
    for k in range(4):
        h=-DEEP*(1-(k*2+1.5)/8.); f=nv; V+=b''.join(struct.pack('>3f',x,h,z)+half(x/TILE)+half(z/TILE)+b'\0'*4 for x,z in ((-X0,-Z0),(-X0,Z0),(X0,-Z0),(X0,Z0))); nv+=4
        ix=[f,f+1,f+2,f+3]; ix=ix if up(ix,V)==want else [f+1,f,f+3,f+2]; R.append([6,len(IX),4,2,0,f,4,0,nM+k,0,0,1]); IX+=ix
    random.seed(7); rows=[]; GX,GZ=2640.,5690.; s0=len(IX); f0=nv
    for i in range(int(2*GZ/STEP)): rows.append((0,-GZ+STEP*(i+.5)+random.uniform(-9,9)))
    for i in range(int(2*GX/STEP)): rows.append((1,-GX+STEP*(i+.5)+random.uniform(-9,9)))
    random.shuffle(rows)
    if os.environ.get('NOSTRIPS'): rows=[]
    for ax,c in rows:
        h=random.uniform(3.8,5.4); u0=random.randrange(16)/16.; j1,j2=random.uniform(-150,150),random.uniform(-150,150); q=random.uniform(-1.2,1.2)
        a,e,lx,lz,ln=((-GX,c+j1),(GX,c+j2),0,q,2*GX) if ax==0 else ((c+j1,-GZ),(c+j2,GZ),q,0,2*GZ)
        if ax: u0-=80
        for (x,z),uu in ((a,u0),(e,u0+ln/FT)): V+=struct.pack('>3f',x,-.6,z)+half(uu)+half(.985)+b'\0'*4+struct.pack('>3f',x+lx,h,z+lz)+half(uu)+half(.015)+b'\0'*4
        IX+=[nv,nv+1,nv+2,nv+3,0xffff,nv+2,nv+3,nv,nv+1,0xffff]; nv+=4
    if rows: R.append([6,s0,len(IX)-s0,len(IX)-s0-2,0,f0,nv-f0,0,nM+4,0,0,1]); assert nv<65535
    ib=take(len(IX)*2,256); b[ib:ib+len(IX)*2]=struct.pack('>%dH'%len(IX),*IX); vb=take(len(V),256); b[vb:vb+len(V)]=V; dr=take(len(R)*48,16)
    for i,r in enumerate(R): struct.pack_into('>12I',b,dr+i*48,*r)
    struct.pack_into('>I',b,nD+31*4,len(R)); ptr(nD+32*4,dr); struct.pack_into('>I',b,nD+42*4,len(IX)); ptr(nD+43*4,ib); mo=m['offset']; ro=st['record_offset']; struct.pack_into('>I',b,mo+8,nv); struct.pack_into('>I',b,ro+12,len(V)); ptr(ro+16,vb); ptr(ro+20,vb+len(V))
    assert len(b)==size; fid=int(os.environ['FID'],16); open(f'{O}/{out}.apfstr','wb').write(b'APFSTR01'+struct.pack('>IIII',fid,0xE26C9B5D,0,size)+struct.pack('>Q',fnv1a(org))+b); print(out,'room left',hex(bd+room-at[0]),'strips',len(rows),'points',nv)
if __name__=='__main__':
    for x in (('o1333_1_field','f1333','field1333'),('o252_0_field','f252','field252'),('o53_1_field','f53','field53'),('o578_1_field','f578','field578')): make(*x)
    Image.open(F+'blades4.png').save(P+'/DD6DF73C99FCDF8F_blades.png')
