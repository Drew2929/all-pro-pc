# menu_look.py: the game's own menu pieces in the Prime Time colours -> bin/textures/packs/Prime Time Menus (from the captured originals in textures/dump)
import glob,os
import numpy as np
from PIL import Image
D='bin/textures/dump/'; P='bin/textures/packs/Prime Time Menus/'; os.makedirs(P,exist_ok=True); A='drop/'
def org(k): f=[x for x in glob.glob(D+k+'*.png')][0]; return Image.open(f).convert('RGBA'),os.path.basename(f)[:-4]
def save(k,im,name):
    a,_=org(k); n=im.width/a.width; assert im.width%a.width==0 and im.height*a.width==im.width*a.height,(k,im.size,a.size); f=f'{P}{k}_{name}.png'; im.save(f)
    if n>1: open(f+'.hires','w').close()
def ramp(l,stops):
    x=[s[0] for s in stops]; return np.stack([np.interp(l,x,[s[1][c] for s in stops]) for c in range(3)],-1)
_p=Image.open(A+'page.png').convert('RGB'); _r,_g,_b=_p.split(); save('BE8552452F909FAD',Image.merge('RGB',(_b,_g,_r)).convert('RGBA'),'page')  # the game reads this one blue first
# outer bars: dark blue metal
rng=np.random.default_rng(2); y,x=np.mgrid[0:1024,0:1024]; b=np.full((1024,1024),1.); b+=.10*(((x+y)//10)%2)+.05*rng.normal(0,1,(1024,1024)); c=np.array([7,12,26.]); save('5B8EB682C2EE3059',Image.fromarray(np.dstack([np.clip(b[...,None]*c,0,255),np.full((1024,1024),255)]).astype('u1')),'bars')
# the thin line: red - white - blue light
t=np.linspace(0,1,512); L=ramp(t,[(0,(150,12,28)),(.22,(228,34,50)),(.44,(255,214,218)),(.5,(255,255,255)),(.56,(206,232,255)),(.78,(44,140,255)),(1,(12,58,150))]); save('C6C065B2B75F0E6F',Image.fromarray(np.dstack([np.broadcast_to(L[None],(512,512,3)),np.full((512,512),255)]).astype('u1')),'line')
def recolor(k,f,name,n=4):
    a,_=org(k); a=a.resize((a.width*n,a.height*n),Image.LANCZOS); x=np.asarray(a).astype('f4'); save(k,Image.fromarray(np.dstack([np.clip(f(x[...,:3]),0,255),x[...,3]]).astype('u1')),name)
def red(c): return np.clip((c[...,0]-c[...,1:].max(-1))/110,0,1)[...,None]
def bars(c):
    l=c.mean(-1); base=ramp(l,[(0,(3,6,14)),(40,(9,17,36)),(150,(26,48,92)),(255,(60,96,160))]); hot=ramp(c[...,0],[(60,(10,46,120)),(160,(38,132,255)),(255,(150,214,255))]); m=red(c); return base*(1-m)+hot*m
recolor('C8C67178FF4EA994',bars,'nav bars')
def panel(c): l=c.max(-1); return ramp(l,[(0,(3,6,14)),(40,(8,24,58)),(90,(12,48,116)),(255,(120,190,255))])
recolor('DA6C749585A32593',panel,'panel')
def frame(c):
    l=c.mean(-1); m=red(c); w=np.clip((l-120)/100,0,1)[...,None]; body=ramp(l,[(0,(4,8,18)),(20,(8,15,32)),(255,(30,60,120))]); head=ramp(c[...,0],[(40,(6,26,72)),(153,(18,82,196)),(255,(40,130,255))]); return (body*(1-m)+head*m)*(1-w)+np.array([112,186,255.])*w
recolor('F65226C69282B00B',frame,'frame')
# the badge: his crest instead of 2K SPORTS
a,_=org('06D1F388D84B0C4C'); c=Image.open(A+'crest.png').convert('RGBA'); S=1024; bb=a.getbbox(); k=S/a.width; w=int((bb[2]-bb[0])*k*1.02); h=int(w*c.height/c.width); o=Image.new('RGBA',(S,S)); q=c.resize((w,h),Image.LANCZOS); o.paste(q,(int((bb[0]+bb[2])/2*k-w/2),int((bb[1]+bb[3])/2*k-h/2)),q); save('06D1F388D84B0C4C',o,'badge')
# one owner per picture: the older ones go aside
for k in ('BE8552452F909FAD','5B8EB682C2EE3059','C6C065B2B75F0E6F','C8C67178FF4EA994','DA6C749585A32593','F65226C69282B00B','06D1F388D84B0C4C'):
    for f in glob.glob('bin/textures/packs/*/'+k+'*'):
        if 'Prime Time Menus' in f: continue
        t='bin/textures/packs/_off/before Prime Time Menus/'+f.replace('\\','/').split('/')[-2]; os.makedirs(t,exist_ok=True); os.rename(f,t+'/'+os.path.basename(f)); print('aside',f)
print(sorted(os.listdir(P)))
