import json,csv,os,hashlib,re
from pathlib import Path
prior=Path(os.environ['PRIOR'])/'WCL_C6_C4_EDF_v1'
new=Path(os.environ['PLAN'])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
for x in (prior/'SHA256SUMS').read_text().splitlines():
 h,f=x.split('  ');assert sha(prior/f)==h
assert sha(prior/'tune_gate.py')==sha(new/'tune_gate.py')
d=json.loads((prior/'plan/design.json').read_bytes())
d.update(protocol='C7_EDF_v1',status='posthoc_added_C7',benchmark_calls=15282,calibration_points=['C7.849.32x32'],parent_sha256=sha(prior/'plan/design.json'),preregistered=sha(Path('audit/preregister.md')))
(new/'plan/design.json').write_text(json.dumps(d,indent=2))
for f in (prior/'plan').glob('*.csv'):
 if f.stem=='references':continue
 rows=list(csv.DictReader(f.open(encoding='utf-8-sig')))
 with (new/'plan'/f.name).open('w') as out:
  w=csv.DictWriter(out,fieldnames=list(rows[0]));w.writeheader()
  for row in rows:
   if row['arm']=='C6':
    w.writerow({k:re.sub('^E([CT])([0-9])',r'L\1\2',x.replace('C6','C7')) for k,x in row.items()})
(new/'SHA256SUMS').write_text(''.join(f'{sha(f)}  {f.relative_to(new)}\n' for f in sorted((new/'plan').glob('*'))+[new/'tune_gate.py']))
