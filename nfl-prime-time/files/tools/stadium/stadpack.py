# stadpack.py <team>...: Madden's stadiums (drop\stad\<team>-N.zip, made by cloud mad/s4/conv.py) into bin\stadiums\<title> and
# bin\textures\packs\<title>. Every stadium stands on the venue "indians"; one byte of each of its pictures is made this stadium's own,
# so that the texture pack's fingerprints never mix.
import sys,os,struct,zlib,ctypes,json,shutil,zipfile,glob,io,xxhash
sys.path.insert(0,'tools/stadium'); sys.dont_write_bytecode=True; os.environ['APF_GAME_FILES']=os.path.abspath('assets')
import apf_package as A
L=ctypes.CDLL('/tmp/sc/fnv.so'); L.f.restype=ctypes.c_uint64; dig=lambda b:L.f(bytes(b),ctypes.c_long(len(b)))
ORDER='bears bengals bills broncos browns buccaneers cardinals chiefs colts commanders cowboys dolphins eagles falcons giants jaguars jets lions niners panthers patriots ravens saints seahawks steelers texans titans vikings'.split()
CAP=dict(packers=81441,bears=61500,bengals=65515,bills=62000,broncos=76125,browns=67431,buccaneers=69218,cardinals=63400,chiefs=76416,colts=67000,commanders=67617,cowboys=80000,dolphins=65326,eagles=67594,falcons=71000,giants=82500,jaguars=67814,jets=82500,lions=65000,niners=68500,panthers=74867,patriots=64628,ravens=70745,saints=73208,seahawks=68740,steelers=68400,texans=72220,titans=69143,vikings=66860)
crc=lambda s:zlib.crc32(s.encode()); P={}
for t in('day','afternoon','night'):
    p=A.load(f'stadium_indians_{t}.iff'); R={r[0]:r for r in p.resources()}; r=R[crc('stadium')]
    q=open(f'test/lambeau/indians_{t}_textures.apfpat','rb').read(); n=struct.unpack_from('>I',q,32)[0]; ed=[]; at=36
    for i in range(n): o,l=struct.unpack_from('>2I',q,at); assert l==1; ed.append((o,q[at+8])); at+=9
    P[t]=(p,R,q[:32],ed,bytes(p.block(0)[r[2][0][0]:r[2][0][1]]),bytes(p.block(1)[r[2][1][0]:r[2][1][1]]))
for team in sys.argv[1:]:
    k=ORDER.index(team)+1 if team!='packers' else 40; Z={}
    for f in sorted(glob.glob(f'drop/stad/{team}-*.zip')):
        z=zipfile.ZipFile(f)
        for n in z.namelist(): Z[n]=z.read(n)
    title,roof=Z['info.txt'].decode().split('\n')[:2]; D=f'bin/stadiums/{title}'; K=f'bin/textures/packs/{title}'; os.makedirs(D,exist_ok=True); os.makedirs(K,exist_ok=True); keys=None
    for t,(p,R,head,ed,b0,b1) in P.items():
        def put(name,new,blk,f):
            r=R[crc(name)]; s,e=r[2][blk]; old=p.block(blk)[s:e]; assert len(new)==len(old),(name,len(new),len(old)); kv=int(r[1],16) if r[1].startswith('0x') else crc(r[1]); open(f'{D}/{f}','wb').write(b'APFSTR01'+struct.pack('>4IQ',r[0],kv,blk,len(new),dig(old))+new)
        put('stadium',Z['stadium.new'],0,f'indians_{t}_stadium.apfstr'); put('crowdanchor',Z['crowdfit.bin'],0,f'indians_{t}_crowdanchor.apfstr'); open(f'{D}/indians_{t}_crowdanchor.apfcrw','wb').write(b'APFCRW01'+Z['crowdfull.bin']); put('stadium_aovis',Z[f'aovis_{t}.new'],1,f'indians_{t}_aovis.apfstr'); put('ground_aovis',Z[f'ground_{t}.new'],1,f'indians_{t}_ground.apfstr')
        if t=='night': put('stadium_radiance',Z['rad_night.new'],1,'indians_night_radiance.apfstr')
        c=bytearray(b1); out=bytearray(head+struct.pack('>I',len(ed)))
        for o,v in ed:
            w=(v+k)&255
            if w==b1[o]: w=(v+100)&255
            c[o]=w; out+=struct.pack('>2IB',o,1,w)
        open(f'{D}/indians_{t}_textures.apfpat','wb').write(out)
        u=lambda o:struct.unpack_from('>I',b0,o)[0]; T=0x24+u(0x24)-1; h=[]
        for i in range(u(0x20)):
            r0=T+i*0xe0; f0,f1,f2=struct.unpack_from('>3I',b0,r0+0x94); s=u(r0+0x6c)-1; h.append('%016X'%xxhash.xxh3_64_intdigest(bytes(c[s:s+u(r0+0x70)]),(f1&63)|((f2&0x1fff)+1)<<8|(((f2>>13)&0x1fff)+1)<<24|(f0>>31)<<40))
        assert keys in(None,h); keys=h
    have=set()
    for n,v in Z.items():
        if n.startswith('pack/'): i=int(n[5:8]); g=f'{keys[i]}_{n[5:]}'; have.add(g); open(f'{K}/{g}','wb').write(v)
    old=[f for f in os.listdir(K) if f not in have]
    if old: os.makedirs(f'test/prev/packs/{title}',exist_ok=True); [shutil.move(f'{K}/{f}',f'test/prev/packs/{title}/{f}') for f in old]
    open(D+'/extra.txt','w').write('indians\n'); open(D+'/roof.txt','w').write(roof+'\n'); open(D+'/surface.txt','w').write('grass\n'); open(D+'/capacity.txt','w').write(f'{CAP[team]}\n'); print(team,title,roof,len(have),'pictures',len(old),'old moved',flush=True)
