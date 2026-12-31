# names the return addresses of bin/crash_report.txt with the linker map
import re,bisect,sys
L=[]
for l in open('source/out/all_pro_football_2k8.map',errors='replace'):
    p=l.split(); m=[x for x in p if re.fullmatch(r'0*1[4][0-9a-f]{7}',x)]
    if m and len(p)>2: L.append((int(m[0],16)-0x140000000,p[1]))
L.sort(); A=[a for a,_ in L]
for l in open('bin/crash_report.txt',errors='replace'):
    l=l.rstrip(); o=[]
    for h in re.findall(r'(?:rva |\+|RVA )?\b(?:0x)?([0-9a-fA-F]{5,16})\b',l):
        v=int(h,16)
        if 0x1000<v<0x3000000: i=bisect.bisect(A,v)-1; o.append(f'{L[i][1]}+{v-A[i]:x}')
    print(l[:150],' '.join(o[:2]))
