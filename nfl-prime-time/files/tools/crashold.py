# crashold.py <old exe>: names the addresses of bin/crash_report.txt although the map belongs to a newer build (same bytes looked up in the new exe)
import re,sys,struct,bisect
def load(p):
    b=open(p,'rb').read(); pe=struct.unpack_from('<I',b,0x3c)[0]; n=struct.unpack_from('<H',b,pe+6)[0]; o=pe+24+struct.unpack_from('<H',b,pe+20)[0]; S=[]
    for i in range(n): nm=b[o+i*40:o+i*40+8].rstrip(b'\0'); vs,va,rs,ra=struct.unpack_from('<4I',b,o+i*40+8); S.append((nm,va,vs,ra,rs))
    return b,S
A,SA=load(sys.argv[1]); N,SN=load('bin/NFL Prime Time Game.exe'); ta=[s for s in SA if s[0]==b'.text'][0]; tn=[s for s in SN if s[0]==b'.text'][0]
L=[]
for l in open('source/out/all_pro_football_2k8.map',errors='replace'):
    p=l.split(); m=[x for x in p if re.fullmatch(r'0*1[4][0-9a-f]{7}',x)]
    if m and len(p)>2: L.append((int(m[0],16)-0x140000000,p[1]))
L.sort(); K=[a for a,_ in L]; T=N[tn[3]:tn[3]+tn[4]]
def name(rva):
    if not ta[1]<=rva<ta[1]+ta[2]: return 'outside'
    f=ta[3]+rva-ta[1]; votes={}
    for off in range(-160,200,20):
        s=A[f+off:f+off+20]; i=T.find(s); c=0
        while i>=0 and c<4: d=i-off+tn[1]; votes[d]=votes.get(d,0)+1; i=T.find(s,i+1); c+=1
    if not votes: return '?'
    d,v=max(votes.items(),key=lambda x:x[1]); i=bisect.bisect(K,d)-1; return f'{L[i][1]}+{d-K[i]:x} ({v} of 18)'
for l in open('bin/crash_report.txt'):
    m=re.search(r'exe rva ([0-9A-F]+)|rsp\+[0-9A-F]+ ([0-9A-F]{5,8})$',l.strip())
    if m: print(l.strip()[:60],'|',name(int(m[1] or m[2],16)),flush=True)
