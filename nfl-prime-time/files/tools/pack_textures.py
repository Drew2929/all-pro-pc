# his pictures (old labels) -> Legacy Edition pack (new labels, sharp copies get a .hires marker)
import os,sys,re,multiprocessing as mp
from PIL import Image
src,dst,tsv=sys.argv[1:4]; M={}
for l in open(tsv):
    f=l.rstrip('\n').split('\t')
    if f[0]!='#': M.setdefault(f[0],(f[1],int(f[2]),int(f[3])))
def one(j):
    p,folder,f=j; k=re.match(r'tex_([0-9A-Fa-f]{16})_(\d+)x(\d+)_(\w+)\.',f)
    if not k or k[1].upper() not in M: return (f,'no label')
    h,W,H=M[k[1].upper()]; o=f'{dst}/{folder}/{h}_{W}x{H}.png'
    im=Image.open(p); im=im.convert('RGBA' if im.mode in('RGBA','LA','P') else 'RGB'); n=min(im.width/W,im.height/H); cap=2 if max(W,H)>=1024 else 4
    n=max(1,min(cap,int(n+.45)))
    if im.size!=(W*n,H*n): im=im.resize((W*n,H*n),Image.LANCZOS)
    im.save(o,compress_level=3)
    if n>1: open(o+'.hires','w').close()
    elif os.path.exists(o+'.hires'): os.replace(o+'.hires',o+'.off')
    return (n,)
if __name__=='__main__':
    J=[]
    for a in sys.argv[4:]:
        d,folder=a.split('=')
        os.makedirs(f'{dst}/{folder}',exist_ok=True)
        J+=[(os.path.join(src,d,f),folder,f) for f in sorted(os.listdir(os.path.join(src,d))) if f.endswith('.png')]
    import collections; C=collections.Counter(); 
    with mp.Pool(4) as p:
        for r in p.imap_unordered(one,J,8): C[r[0] if len(r)==1 else r[1]]+=1
    print(C)
