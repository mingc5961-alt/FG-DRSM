import json,gzip,os,hashlib,csv
from pathlib import Path
root=Path(os.environ['ROOT']);d=Path(__file__).parent
p=root/'run01_data/shards'/json.loads((d/'run01_shards.json').read_text())['freeze']/'W0945'
data=[]
for f in sorted(p.glob('*.json.gz')):
 ev=[json.loads(x) for x in gzip.open(f)];full=[x for x in ev if x['t']<=170 and 'L' in x]
 data.append(dict(task=f.name,opportunities=len(ev),eligible=len(full),censored_at_170=sum(abs(x['t']-170.0031)<1e-8 for x in ev),events=sum(x['d']>x['L']+1e-8 for x in full),effective=sum(min(x['d'],x['L']) for x in full)))
print(len(data),sum(x['eligible'] for x in data),sum(x["censored_at_170"] for x in data))
with (d/'old_raw/W0945.csv').open('w') as fp:
 w=csv.DictWriter(fp,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
with gzip.open(Path(os.environ['A'])/'geometry_resolution.csv.gz','rt') as fp:
 geom=[x for x in csv.DictReader(fp) if x['task'].startswith('W0945_')]
ok=[x for x in geom if float(x['t'])+10<=180]
print('resolution',len(geom),len(ok),len(geom)-len(ok))
assert len(ok)==9050 and len(geom)==9189
assert all(abs(float(x['t'])-170.0031)<1e-8 for x in geom if float(x['t'])+10>180)
with gzip.open(d/'old_raw/W0945_resolution.csv.gz','wt') as fp:
 w=csv.DictWriter(fp,fieldnames=list(ok[0]));w.writeheader();w.writerows(ok)
