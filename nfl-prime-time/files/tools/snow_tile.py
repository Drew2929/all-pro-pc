# Madden 17's own snow picture (his game) as a tile for the ray tracing pass: 512x512 RGBA with all smaller sizes -> bin/data/rt/snow.rgba
import numpy as np
from PIL import Image
a=np.asarray(Image.open('../madden-look/snow/SNOW_SMOOTH_COL.png').convert('RGB')).astype('f4'); a=np.concatenate([a,a[::-1,::-1]],0); H,W=a.shape[:2]
def blur(x,s):
    k=np.exp(-np.fft.fftfreq(W)[None]**2*2*(np.pi*s)**2)*np.exp(-np.fft.fftfreq(H)[:,None]**2*2*(np.pi*s)**2); return np.stack([np.fft.ifft2(np.fft.fft2(x[...,c])*k).real for c in range(3)],-1)
# seamless: the slow change across the picture goes out, the grain stays and gets a little stronger
hi=a-blur(a,40); big=blur(a,40).mean((0,1)); yy,xx=np.mgrid[0:H,0:W]
w=np.minimum(np.minimum(xx,W-1-xx),np.minimum(yy,H-1-yy)); w=np.clip(w/24.,0,1)[...,None]; roll=np.roll(hi,(H//2,W//2),(0,1)); t=hi*w+roll*(1-w)
o=np.clip(big/big.mean()*.5+t/255.*2.1,0,1); im=Image.fromarray((o*255+.5).astype('u1')); out=b''; s=512
while s: out+=im.resize((s,s),Image.BOX).convert('RGBA').tobytes(); s//=2
open('bin/data/rt/snow.rgba','wb').write(out); print(len(out),o.mean((0,1)),o.std())
