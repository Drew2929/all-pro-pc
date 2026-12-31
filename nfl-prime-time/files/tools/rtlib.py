import numpy as np,struct
class G:
    def __init__(s,d):
        s.R=[(0xA0000000,np.memmap(d+'/rt_phys.bin','u1','r')),(0x82000000,np.memmap(d+'/rt_image.bin','u1','r')),(0x40000000,np.memmap(d+'/rt_heap.bin','u1','r'))]
        s.E=[l.split() for l in open(d+'/rt_events.txt')]
    def b(s,p,n):
        for a,m in s.R:
            if a<=p and p+n<=a+len(m): return bytes(m[p-a:p-a+n])
        raise ValueError('%08X'%p)
    def u(s,p): return struct.unpack('>I',s.b(p,4))[0]
    def f(s,p,n): return np.frombuffer(s.b(p,n*4),'>f4').astype('f4')
