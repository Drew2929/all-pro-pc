import struct,glob,sys,collections
b=open(sys.argv[1] if len(sys.argv)>1 and sys.argv[1].endswith('.ROS') else glob.glob('bin/saves/B13*/54540807/00000001/Roster.ROS/Roster.ROS')[0],'rb').read(); u=lambda o:struct.unpack_from('>I',b,o)[0]; ptr=lambda o:o+u(o)-1
def w(o):
    s=''
    while 0<=o<len(b)-1:
        c=b[o]<<8|b[o+1]; o+=2
        if not c or len(s)>30: break
        s+=chr(c) if c<128 else '?'
    return s
N,Q,S=2254,336,0x14C; TB,TS=0xb8078,0x180
P={Q+i*S:i for i in range(N)}
def name(r): return w(ptr(r+4))+' '+w(ptr(r))
teams={}
for t in range(40):
    o=TB+t*TS; teams[w(ptr(o+0xa8))]=[ptr(o+k) for k in range(0,TS,4) if ptr(o+k) in P]
