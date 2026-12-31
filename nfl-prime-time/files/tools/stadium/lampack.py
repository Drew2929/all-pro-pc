# puts Madden's Lambeau into the game's stadium folder: new bytes for the venue "indians" (day / afternoon / night), used only as the extra entry "Lambeau Field"
import sys,os,struct,zlib,ctypes,json,shutil
sys.path.insert(0,'tools/stadium'); sys.dont_write_bytecode=True; os.environ['APF_GAME_FILES']=os.path.abspath('assets')
import apf_package as A
L=ctypes.CDLL('/tmp/sc/fnv.so'); L.f.restype=ctypes.c_uint64; dig=lambda b:L.f(bytes(b),ctypes.c_long(len(b)))
I=sys.argv[1]; OUT=sys.argv[2]; D=f'{OUT}/stadiums/Lambeau Field'; K=f'{OUT}/textures/packs/Lambeau Field'; os.makedirs(D,exist_ok=True); os.makedirs(K,exist_ok=True); rd=lambda n:open(f'{I}/{n}','rb').read()
def put(p,name,new,blk,f):
    r=[x for x in p.resources() if x[0]==zlib.crc32(name.encode())][0]; s,e=r[2][blk]; old=p.block(blk)[s:e]; assert len(new)==len(old),(name,len(new),len(old)); kv=int(r[1],16) if r[1].startswith('0x') else zlib.crc32(r[1].encode()); open(f'{D}/{f}','wb').write(b'APFSTR01'+struct.pack('>4IQ',r[0],kv,blk,len(new),dig(old))+new)
for t in('day','afternoon','night'):
    p=A.load(f'stadium_indians_{t}.iff'); put(p,'stadium',rd('stadium.new'),0,f'indians_{t}_stadium.apfstr'); put(p,'crowdanchor',rd('crowdfit.bin'),0,f'indians_{t}_crowdanchor.apfstr'); open(f'{D}/indians_{t}_crowdanchor.apfcrw','wb').write(b'APFCRW01'+rd('crowdfull.bin')); put(p,'stadium_aovis',rd(f'aovis_{t}.new'),1,f'indians_{t}_aovis.apfstr'); put(p,'ground_aovis',rd(f'ground_{t}.new'),1,f'indians_{t}_ground.apfstr'); shutil.copy(f'test/lambeau/indians_{t}_textures.apfpat',D)
    if t=='night': put(p,'stadium_radiance',rd('rad_night.new'),1,'indians_night_radiance.apfstr')
open(D+'/extra.txt','w').write('indians\n'); open(D+'/roof.txt','w').write('open\n'); open(D+'/surface.txt','w').write('grass\n')
for f in os.listdir(I+'/pack'): shutil.copy(f'{I}/pack/{f}',K)
print(sorted(os.listdir(D)),len(os.listdir(K)))
