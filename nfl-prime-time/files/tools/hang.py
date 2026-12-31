import re,bisect,sys
L=[]
for l in open('source/out/all_pro_football_2k8.map',errors='replace'):
    p=l.split(); m=[x for x in p if re.fullmatch(r'0*1[4][0-9a-f]{7}',x)]
    if m and len(p)>2: L.append((int(m[0],16)-0x140000000,p[1]))
L.sort(); A=[a for a,_ in L]
def nm(m): v=int(m[1],16); i=bisect.bisect(A,v)-1; return f'{L[i][1].replace("__imp__","")[:60]}+{v-A[i]:x}'
for l in open('test/out/rt.txt',errors='replace'):
    if 'hang thread' in l: print(re.sub(r'EXE\+([0-9A-F]+)',nm,l.strip())[:1500]); print()
