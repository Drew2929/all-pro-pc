# scenes.py: only some files anew (drop\sp\w*.zip: <team>/stadium.new, aovis_<time>.new, ground_<time>.new) into the installed stadiums
import zipfile,glob
T={}
for f in glob.glob('drop/stad/*.zip'):
    z=zipfile.ZipFile(f)
    if 'info.txt' in z.namelist(): T[f.replace('\\','/').split('/')[-1].split('-')[0]]=z.read('info.txt').decode().split('\n')[0]
n_=0
for z in sorted(glob.glob('drop/sp/x*.zip')):
    z=zipfile.ZipFile(z)
    for n in z.namelist():
        t,f=n.split('/'); new=z.read(n)
        for d in('day','afternoon','night') if f=='stadium.new' else (f.split('_')[1][:-4],):
            p=f'bin/stadiums/{T[t]}/indians_{d}_{f.split("_")[0] if "_" in f else "stadium"}.apfstr'; b=open(p,'rb').read(); assert len(b)==32+len(new),p; open(p,'wb').write(b[:32]+new); n_+=1
print(len(T),'stadiums',n_,'files')
