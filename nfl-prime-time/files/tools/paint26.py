# the field's paint (lines, ticks, numbers, logos) at full strength instead of 60 %: paint26.py [strength]
import struct,glob,sys,os
v=float(sys.argv[1]) if len(sys.argv)>1 else .95
for f in sorted(glob.glob('test/prev/grass-morning/fields/*.apfstr')):
    q=open(f,'rb').read(); b=bytearray(q[32:]); u=lambda o:struct.unpack_from('>I',b,o)[0]; M=0x38+u(0x38)-1; n=u(0x30); r=[]
    for i in range(n):
        e=M+i*40; bl=e+32+u(e+32)-1; w=[u(bl+j*4) for j in range(64)]; h=[j for j in range(12,56) if w[j] in(0x3f19999a,0x3ecccccd)]
        fl=[(j,round(struct.unpack('>f',struct.pack('>I',x))[0],3)) for j,x in enumerate(w[:60]) if 0x3c000000<x<0x42000000]
        r.append((i,hex(w[0]),h,fl[:9]))
        for j in h: struct.pack_into('>f',b,bl+j*4,v)
    if f.endswith('field1333.apfstr'): [print(x) for x in r if x[2]]
    open('bin/stadiums/Madden Grass/'+os.path.basename(f),'wb').write(q[:32]+b)
