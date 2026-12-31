# sheet2.py out.jpg cols width files...  (cuts the 16:9 middle out of the wide window)
import sys
from PIL import Image
out,cols,w=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); fs=sys.argv[4:]; h=w*9//16
o=Image.new('RGB',(w*cols,h*((len(fs)+cols-1)//cols)))
for i,f in enumerate(fs):
    a=Image.open(f).convert('RGB'); W,H=a.size
    if W/H>1.8: c=H*16//9; a=a.crop(((W-c)//2,0,(W+c)//2,H))
    o.paste(a.resize((w,h),Image.LANCZOS),(i%cols*w,i//cols*h))
o.save(out,quality=90)
