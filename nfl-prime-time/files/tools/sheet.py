# contact sheet of the test pictures: sheet.py <out.jpg> <cols> <first> <last>
import sys,glob,os
from PIL import Image
o,c,a,b=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]); F=[f for f in sorted(glob.glob(os.path.expanduser('~/mnt/e/recomp/nfl-prime-time/test/'+(sys.argv[5] if len(sys.argv)>5 else 'out')+'/shot_*.bmp'))) if a<=int(f[-8:-4])<=b]
W=1900//c; ims=[]
for f in F:
    im=Image.open(f); w,h=im.size
    if w/h>2.5: k=int(h*16/9); im=im.crop(((w-k)//2,0,(w+k)//2,h))
    ims.append(im.resize((W,W*9//16),Image.LANCZOS))
R=(len(ims)+c-1)//c; S=Image.new('RGB',(W*c,R*(W*9//16)))
for i,m in enumerate(ims): S.paste(m,((i%c)*W,(i//c)*(W*9//16)))
S.save(os.path.expanduser(o),quality=88); print(len(ims),S.size)
