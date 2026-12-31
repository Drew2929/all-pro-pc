# helmets.py: 2026 helmets for the teams whose art was from 2004 (shell colour, stripe, his modern logos). Originals kept in test/helmets-2004.
import os,re,json,shutil
import numpy as np
from PIL import Image,ImageDraw,ImageChops
P='bin/textures/packs/Team Uniforms/'; S=json.load(open('test/slots.json')); K='test/helmets-2004/'; os.makedirs(K,exist_ok=True); N=2048
def logo(t):
    a=Image.open(f'bin/textures/packs/Logos/{S[t][1]}/logo.png').convert('RGBA'); return a.crop(a.getchannel('A').point(lambda v:255 if v>8 else 0).getbbox())
def folder(t): return P+f'{t} ({S[t][0]:02d})/'
def old(t):
    k=K+t+'.png'
    if not os.path.exists(k): shutil.copy2(folder(t)+'helmet.png',k)
    return Image.open(k).convert('RGBA').resize((N,N),Image.LANCZOS)
def shell(c): return Image.new('RGBA',(N,N),c+(255,))
def stripe(im,bands):  # (half width in 1/1000 of the picture, colour), widest first; the shape of the old art: x middle, y .06-.70
    d=ImageDraw.Draw(im); c=N/2
    for w,col in bands:
        w=w/1000*N; d.polygon([(c-w*1.12,.0605*N),(c+w*1.12,.0605*N),(c+w,.70*N),(c-w,.70*N)],fill=col+(255,))
def put(im,lg,w,cx=.205,cy=.645,mirror='right'):  # his logos look to the right; on the picture the left one looks right, the right one is mirrored
    W=int(w*N); H=int(W*lg.height/lg.width); l=lg.resize((W,H),Image.LANCZOS); r=l.transpose(Image.FLIP_LEFT_RIGHT) if mirror=='right' else l
    im.alpha_composite(l,(int(cx*N-W/2),int(cy*N-H/2))); im.alpha_composite(r,(int((1-cx)*N-W/2),int(cy*N-H/2)))
def tint(lg,c): a=lg.getchannel('A'); o=Image.new('RGBA',lg.size,c+(0,)); o.putalpha(a); return o
def horns(t,shell_c,col):  # the old Rams horn in new colours
    a=np.asarray(old(t)).astype('f4')[...,:3]; bg=a[5,5]; m=np.clip(np.abs(a-bg).sum(-1)/170,0,1)[...,None]; return Image.fromarray(np.dstack([bg*0+np.array(shell_c)*(1-m)+np.array(col)*m,np.full((N,N),255)]).astype('u1'),'RGBA')
WHITE=(250,250,250)
def commanders():
    im=shell((90,20,20)); l=logo('Commanders'); put(im,tint(l,(255,182,18)),.25,mirror='no'); return im   # gold W
def keep_shape(l,inner,outer): return l
H={}
H['Commanders']=commanders
def f():
    im=shell(WHITE); stripe(im,[(46,(200,16,46)),(38,(68,149,209))]); put(im,logo('Titans'),.21,mirror='no'); return im
H['Titans']=f
H['Rams']=lambda:horns('Rams',(0,53,148),(255,209,0))
def f():
    im=shell(WHITE); stripe(im,[(44,(0,51,141)),(34,WHITE),(26,(198,12,48)),(13,(0,51,141))]); put(im,logo('Bills'),.31); return im
H['Bills']=f
def f():
    im=shell(WHITE); put(im,logo('Chargers'),.38,cx=.215,cy=.62); return im
H['Chargers']=f
def f():
    im=shell((0,34,68)); put(im,logo('Seahawks'),.33,cx=.19); return im
H['Seahawks']=f
def f():
    im=shell((12,14,16)); put(im,logo('Jaguars'),.24); return im
H['Jaguars']=f
def f():
    im=shell((0,86,55)); stripe(im,[(40,WHITE),(26,(0,86,55))]); put(im,logo('Jets'),.31,mirror='no'); return im
H['Jets']=f
def f():
    im=shell(WHITE); stripe(im,[(44,(0,142,151)),(34,WHITE),(28,(252,76,2)),(16,(0,142,151))]); put(im,logo('Dolphins'),.27); return im
H['Dolphins']=f
def f():
    im=shell((166,174,180)); stripe(im,[(48,(0,118,182)),(36,WHITE),(26,(0,118,182))]); put(im,logo('Lions'),.27); return im
H['Lions']=f
def f():
    im=shell((60,52,45)); put(im,logo('Buccaneers'),.29); return im
H['Buccaneers']=f
def f():
    im=old('Panthers'); L=np.asarray(im).copy(); L[int(.5*N):,:int(.40*N)]=L[5,5]; L[int(.5*N):,int(.60*N):]=L[5,5]; im=Image.fromarray(L); put(im,logo('Panthers'),.30); return im
H['Panthers']=f
if __name__=='__main__':
    for t,g in H.items(): old(t); im=g(); im.resize((2048,2048)).save(folder(t)+'helmet.png'); print(t,im.size)
    L=sorted(S,key=lambda t:S[t][0]); o=Image.new('RGB',(8*300,4*300))
    for t in L: o.paste(Image.open(folder(t)+'helmet.png').convert('RGB').resize((296,296),Image.LANCZOS),(S[t][0]%8*300,S[t][0]//8*300))
    o.save('test/hel.jpg',quality=90)
