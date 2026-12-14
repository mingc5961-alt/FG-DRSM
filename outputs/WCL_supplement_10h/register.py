from plan_extra import *
from datetime import datetime,timezone
from hashlib import sha256
def h(p):return sha256(p.read_bytes()).hexdigest()
assert not (s/'registration.json').exists()
assert not (d/'accepted.json').exists()
assert len(z)==436 and sum(int(x['n']) for x in z)==66048
assert sum(int(x['n']) for x in z if x['physical']==x['cell'])==62592
for r in z:
 if r['physical']!=r['cell']:
  a=next(c for c in z if c['cell']==r['physical'])
  assert a['split']==r['split'] and key(a)==key(r)
with (s/'matrix.csv').open('w') as fp:
 w=csv.DictWriter(fp,fieldnames=list(z[0]));w.writeheader();w.writerows(z)
files=[s/'SUPPLEMENT.md',s/'matrix.csv',s/'plan_extra.py',s/'register.py',d/'final_lock.json',d/'worlds_TEST.json',d/'eligibility.csv',d/'choices.json',d/'latency.csv',d/'locked_plan/design.json',d/'locked_plan/matrix.csv']
obj=dict(utc=datetime.now(timezone.utc).isoformat(),files={str(f):h(f) for f in files},classification='added_exploratory_before_primary_unblinding',keys=66048,reused=3456,new=62592,draws=10000,seed=20261213,workers=16)
(s/'registration.json').write_text(json.dumps(obj,indent=1))
print(h(s/'registration.json'))
