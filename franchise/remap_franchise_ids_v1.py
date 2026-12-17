"""Remap player record ids in the franchise save after roster v42 moved players into other records (v1, Nov 7).
usage: python remap_franchise_ids_v1.py <franchise_v1.json> <id_map.json>   (backup made next to the save)"""
import json, sys, shutil
save, mp = sys.argv[1:3]
shutil.copy2(save, save + '.pre-v42-remap')
st = json.load(open(save)); m = json.load(open(mp))
def rk(d): return {m.get(k, k) if isinstance(k, str) else k: v for k, v in d.items()}
n = 0
for season, b in st.get('stats', {}).items():
    for part in ('regular', 'playoffs', 'team'):
        if part in b:
            new = {}
            for k, v in b[part].items():
                new[str(m.get(k, k))] = v; n += 1
            b[part] = new
for h in st.get('history', []):
    for a in (h.get('awards') or {}).values():
        if a and 'id' in a: a['id'] = str(m.get(str(a['id']), a['id']))
json.dump(st, open(save, 'w'), indent=1)
print('remapped', n, 'entries')
