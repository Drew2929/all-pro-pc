# every picture in the game: label in the old build (fnv over 8 bytes) -> label in Legacy Edition (xxh3, seeded)
import sys,os,struct,ctypes,multiprocessing as mp
sys.path.insert(0,os.path.expanduser('~/mnt/APF-2K8-Mod-Studio/app/tools'))
import apf_outer,apf_inner,xxhash
from pathlib import Path
L=ctypes.CDLL('/tmp/sc/h7a.so'); L.fnv8.restype=ctypes.c_uint64
for f in ('h7a','heads'): getattr(L,f).restype=ctypes.c_long
A=apf_outer.parse_archive(Path(os.path.expanduser(sys.argv[1])))
def fast(data,size,shift):
    o=ctypes.create_string_buffer(size); r=L.h7a(bytes(data),ctypes.c_long(len(data)),o,ctypes.c_long(size),shift)
    if r: raise ValueError(r)
    return o.raw
apf_inner.decompress_h7a=fast
def one(k):
    e=A.entries[k]; out=[]
    try:
        with apf_inner.ArchiveReader(A) as r:
            R=apf_inner.parse_iff(r,e); B=[apf_inner.decode_block(r,R,i,1<<30) for i in range(len(R.blocks))]
    except Exception as x: return [('#',e.table_index,repr(x)[:80])]
    for f in R.files:
        P=[p for p in f.parts]; p0=P[0]; b=B[p0.block_index][p0.offset:p0.offset+p0.length]
        hs=(ctypes.c_uint32*4000)(); n=L.heads(b,ctypes.c_long(len(b)),hs,ctypes.c_long(4000))
        for h in hs[:n]:
            u=lambda o:struct.unpack_from('>I',b,h+o)[0]
            f0,f1,f2=u(0x94),u(0x98),u(0x9c); sz=u(0x70); w,H=(f2&0x1fff)+1,((f2>>13)&0x1fff)+1; ptr=u(0x6c); seed=(f1&63)|w<<8|H<<24|(f0>>31)<<40
            c=[]
            if len(P)>1:
                q=P[1]; blk=B[q.block_index]
                for off in (ptr,(ptr-1)&0xffffffff,0):
                    if off+sz<=q.length: c.append((blk,q.offset+off))
            t=h+0x6c+ptr-1
            if 0<=t and t+sz<=len(b): c.append((b,t))
            seen=set()
            for blk,o in c:
                d=blk[o:o+sz]; k1=L.fnv8(d,ctypes.c_long(sz))
                if k1 in seen: continue
                seen.add(k1); out.append(('%016X'%k1,'%016X'%xxhash.xxh3_64_intdigest(d,seed),w,H,f1&63,sz,e.table_index,f.index,f.name,h))
    return out
if __name__=='__main__':
    a,z=int(sys.argv[2]),int(sys.argv[3])
    with mp.Pool(4) as p, open(sys.argv[4],'w') as g:
        for r in p.imap_unordered(one,range(a,min(z,len(A.entries)))):
            for x in r: g.write('\t'.join(map(str,x))+'\n')
