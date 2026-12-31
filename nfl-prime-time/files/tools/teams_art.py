# puts uniforms, logos and end zones on the right teams for his roster order
import os,sys,re,json,shutil,struct
import numpy as np
from PIL import Image
sys.path.insert(0,'tools/textures'); import team_logos
R='bin/saves/B13EBABEBABEBABE/54540807/00000001/Roster.ROS/Roster.ROS'; P='bin/textures/packs'; LE='../legacy-edition/LE/bin/textures/packs'
from pathlib import Path
data=Path(R).read_bytes()
cat,rows=team_logos._saved(Path(R),0,0)
OLD={'Commanders':'Redskins'}; slots={v[0]:(k,cat[v[1]]) for k,v in rows.items()}; assert len(slots)==32
def off(p):
    d=P+'/_off/'+p; os.makedirs(os.path.dirname(d),exist_ok=True)
    if os.path.exists(P+'/'+p) and not os.path.exists(d): os.rename(P+'/'+p,d)
# uniforms
src=LE+'/Team Uniforms'; dst=P+'/Team Uniforms'; off('Team Uniforms'); os.makedirs(dst,exist_ok=True); names=os.listdir(src); csv=['Texture slot,Team']
for t,(s,_) in sorted(slots.items(),key=lambda x:x[1][0]):
    o=[n for n in names if n.startswith(OLD.get(t,t)+' (')][0]; d=f'{dst}/{t} ({s:02d})'; os.makedirs(d,exist_ok=True)
    for f in os.listdir(f'{src}/{o}'):
        if f.endswith('.txt'): continue
        shutil.copy2(f'{src}/{o}/{f}',f'{d}/{f}')
    T=open(f'{src}/{o}/pack.txt').read(); T=re.sub(r'415046550\d([0-9A-F]{2})(\d\d\d\d)|4150465500([0-9A-F]{2})([0-9A-F]{4})',lambda m:'4150465500%02X%s'%(s,m[4] or m[2]),T); open(f'{d}/pack.txt','w').write(T); csv.append(f'{s:02d},{t}')
open(dst+'/TEAM_SLOTS.csv','w').write('\n'.join(csv))
# logos, end zones from his full colour masks
RT=os.path.expanduser('~/mnt/h/PC Games/NFL PRIME TIME/apf2k8-rex/roster_tools/'); A={'Commanders':'WAS','Rams':'LAR','Chargers':'LAC','Raiders':'LV'}
abbr={v[0]:None for v in rows.values()}
import re as _r
AB=dict(Eagles='PHI',Jets='NYJ',Bears='CHI',Panthers='CAR',Broncos='DEN',Dolphins='MIA',Commanders='WAS',Lions='DET',Cowboys='DAL',Packers='GB',Steelers='PIT',Giants='NYG',Rams='LAR',Patriots='NE',Browns='CLE',Chiefs='KC',Raiders='LV',Texans='HOU',Seahawks='SEA',Cardinals='ARI',Buccaneers='TB',Falcons='ATL',Vikings='MIN',Bills='BUF',Ravens='BAL',Bengals='CIN',Colts='IND',Jaguars='JAX',Titans='TEN',Chargers='LAC',Saints='NO'); AB['49ers']='SF'
crest=json.load(open(RT+'crest_map_rgb_v17.json')); ez=json.load(open(RT+'endzone_map_v18.json')); T0='../madden-look/textures/'
def find(d,h):
    f=[x for x in os.listdir(T0+d) if x.startswith('tex_'+h)]; return np.asarray(Image.open(T0+d+'/'+f[0]).convert('RGBA')).astype(np.float32)/255 if f else None
off('Logos'); off('NFL Logos'); off('NFL End Zones'); off('NFL Wordmarks'); rep=[]
for t,(s,folder) in slots.items():
    c=crest[AB[t]][0]; l0,l1=find('logos',c['l0']),find('logos',c['l1']); w=l0[...,[2,1,0]]; k=l1[...,2]
    cov=np.clip(w.max(-1)+k,0,1); rgb=np.where(cov[...,None]>.02,w/np.maximum(cov[...,None],.02),0)
    im=Image.fromarray((np.clip(np.dstack([rgb,cov]),0,1)*255+.5).astype(np.uint8)); d=f'{P}/Logos/{folder}'; os.makedirs(d,exist_ok=True)
    im.resize((1280,1280),Image.LANCZOS).save(d+'/logo.png'); open(d+'/logo.png.fullcolor','w').close(); Image.new('RGBA',(512,512),(0,0,0,136)).save(d+'/logo layer 2.png'); H=['logo layer 2.png']
    e=ez.get(AB[t]); q=find('endzone_art',e['l0']) if e else None
    if q is not None:
        Image.fromarray((q[...,:3]*255+.5).astype(np.uint8)).resize((4096,1024),Image.LANCZOS).save(d+'/endzone.png'); open(d+'/endzone.png.fullcolor','w').close(); Image.new('RGBA',(512,512),(0,0,0,136)).save(d+'/endzone layer 2.png'); H.append('endzone layer 2.png'); rep.append((t,folder,q.shape))
    open(d+'/hidden.txt','w').write('\n'.join(H)+'\n')
print(rep[:4]); print({t:v for t,v in slots.items()})
