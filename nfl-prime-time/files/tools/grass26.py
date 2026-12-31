# the field in Madden 26's colors (Drew's own picture test\m26.png and video): warm sunny green, soft mottling, faint mowing stripes, fine
# criss-cross blades, bright lines. grass26.py [shade] [stripe]; originals: test\prev\grass-morning
import os,sys,glob,shutil,numpy as np
from PIL import Image,ImageFilter
P='bin/textures/packs/'; B='test/prev/grass-morning/'; sh=float(sys.argv[1]) if len(sys.argv)>1 else .4; st=float(sys.argv[2]) if len(sys.argv)>2 else .5
for d in('Field Grass HD','Madden Grass','Field line paint'):
    if not os.path.isdir(B+d): shutil.copytree(P+d,B+d)
for f,(r,g,b) in (('A1EC526E08239280_grass',(141,173,75)),('84515A1FA7B77AC2_grass_dark',(73,91,37))):
    a=np.asarray(Image.open(f'{B}Field Grass HD/{f}.png').convert('RGB')).astype('f4'); l=a@np.array([.3,.59,.11],'f4'); m=l.mean()
    row=l.mean(1); k=np.ones(65)/65; row=np.convolve(np.r_[row[-32:],row,row[:32]],k,'valid'); l=l-(row-m)[:,None]*(1-st); l=l/m                       # the stripes softer
    c=a/np.maximum(l[...,None],.05); c=c/c.mean((0,1)); c=1+(c/c.mean(2,keepdims=True)-1)*.35                                                                # the blue and brown clouds nearly gone
    x=np.array([r,g,b],'f4')*(1+(l-1)*.8)[...,None]*c; Image.fromarray(x.clip(0,255).astype('u1')).save(f'{P}Field Grass HD/{f}.png'); print(f,x.mean((0,1)).round())
for f in glob.glob(B+'Madden Grass/*shade*.png'):
    a=np.asarray(Image.open(f)).copy(); a[...,3]=(a[...,3]*sh).astype('u1'); Image.fromarray(a).save(P+'Madden Grass/'+os.path.basename(f))
a=np.asarray(Image.open('drop/g_blades.png')).astype('f4').copy(); a[...,:3]*=np.array([.86,.92,.92],'f4'); Image.fromarray(a.clip(0,255).astype('u1')).save(P+'Madden Grass/DD6DF73C99FCDF8F_blades.png')
# the grass outside the lines and the indoor / artificial tiles: the same grass
T=np.asarray(Image.open(P+'Field Grass HD/A1EC526E08239280_grass.png')).astype('f4'); l=T.mean(2); l=l/np.maximum(np.asarray(Image.fromarray(l).filter(ImageFilter.BoxBlur(300)) if 0 else np.convolve(np.r_[l.mean(1)[-200:],l.mean(1),l.mean(1)[:200]],np.ones(401)/401,'valid')[:,None]),1)
def tile(key,name,n,col):
    q=l[1000:1000+n,1000:1000+n]; w=n//8; r=np.linspace(0,1,w,dtype='f4')     # seams blended so that it repeats
    q=q.copy(); o=l[1000:1000+n,1000+n:1000+n+w]; q[:,:w]=o*(1-r)+q[:,:w]*r; big=l[1000:1000+n+w,1000:1000+n]; q[:w]=big[n:n+w]*(1-r)[:,None]+q[:w]*r[:,None]
    x=np.array(col,'f4')*(1+(q/q.mean()-1)*.8)[...,None]; f=f'{P}Field Grass HD/{key}_{name}.png'; Image.fromarray(x.clip(0,255).astype('u1')).save(f); open(f+'.hires','w').close()
tile('70913067B3709768','outside',1024,(141,173,75)); tile('E5176089A4149D97','turf_outside',1024,(104,130,56))
shutil.copy(P+'Field Grass HD/A1EC526E08239280_grass.png',P+'Field Grass HD/36270F45C1492CFE_turf.png'); a=np.asarray(Image.open(P+'Field Grass HD/36270F45C1492CFE_turf.png')).astype('f4')*.8; Image.fromarray(a.astype('u1')).save(P+'Field Grass HD/36270F45C1492CFE_turf.png'); open(P+'Field Grass HD/36270F45C1492CFE_turf.png.hires','w').close()
# the painted lines: bolder, white, with a rough edge
rng=np.random.default_rng(3); n=512; x=(np.arange(n)+.5)/n*128
def noise(sig): a=rng.normal(0,1,(n,n)).astype('f4'); f=np.fft.rfft2(a); ky=np.fft.fftfreq(n)[:,None]; kx=np.fft.rfftfreq(n)[None]; a=np.fft.irfft2(f*np.exp(-2*(np.pi*sig)**2*(kx**2+ky**2)),s=(n,n)); return a/a.std()
for key,c in (('28BF618A8A53F037',64.5),('563F9360DE616063',62.)):
    e=12.5-np.abs(x-c)[None]+noise(3)*1.1+noise(1.2)*.7; v=np.clip(e*.8,0,1)*255; v*=np.clip(1.02-.10*np.maximum(noise(1.5),0),.6,1)
    if key[0]=='5': v[:16]=0
    f=f'{P}Field line paint/{key}_stripe.png'; Image.fromarray(np.repeat(v[...,None],3,2).astype('u1')).save(f); open(f+'.hires','w').close()

