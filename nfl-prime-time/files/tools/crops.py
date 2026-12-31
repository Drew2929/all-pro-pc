# crops.py out.jpg cols w h  file:x:y ...   cuts w x h pieces at full size
import sys
from PIL import Image
out,cols,w,h=sys.argv[1],*map(int,sys.argv[2:5]); a=sys.argv[5:]
o=Image.new('RGB',(w*cols,h*((len(a)+cols-1)//cols)))
for i,s in enumerate(a):
    f,x,y=s.split(':'); o.paste(Image.open(f).convert('RGB').crop((int(x),int(y),int(x)+w,int(y)+h)),(i%cols*w,i//cols*h))
o.save(out,quality=92)
