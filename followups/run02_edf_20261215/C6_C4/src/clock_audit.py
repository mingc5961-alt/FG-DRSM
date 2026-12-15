"""Read-only latency sensitivity against the imported trace gaps. Does not modify any clock."""
import os,hashlib,csv,json
from pathlib import Path
import numpy as np
B=Path(os.environ['B'])
R=B/'results'
F=R/'benchmark'
H=json.loads((F/'hardware.json').read_bytes())
inputs=json.loads((F/'inputs.json').read_bytes())
jobs=json.loads((R/'development_lock.json').read_bytes())
for f,h in jobs['timing'].items():assert hashlib.sha256((B/f).read_bytes()).hexdigest()==h
t=np.array([row[-1] for row in inputs]).reshape(6,849)
gaps=np.diff(t)
assert np.allclose(gaps,gaps[0],atol=1e-10,rtol=0)
s=[]
for row in csv.DictReader((R/'latency.csv').open()):
 arm=row['arm'];clock=jobs['clocks'][arm]
 ns=np.stack([np.load(F/f'{rep}-{arm}.npy') for rep in range(3)])
 assert np.percentile(ns*1.e-6,95)/1000==clock and clock==float(row['P95_ms'])/1000
 assert ns.shape==(3,5094)
 # Raw timing series have no FIFO and exclude the last call of each trace.
 for i in [None,0,1,2]:
  times=ns if i is None else ns[i:i+1]
  seconds=times.reshape(-1,6,849)[:,:,:-1]*1.e-9
  n=seconds.size
  gap=seconds-gaps[None]
  s.append(dict(arm=arm,rep='pooled' if i is None else i,calls=times.size,adjacent_comparisons=n,observed_P95_ms=np.percentile(times*1.e-6,95),injected_P95_ms=clock*1000,
     injected_over_gap_count=int((clock>gaps[0]+1e-12).sum()),injected_after_next_decision_count=int((clock+.0031>gaps[0]+1e-12).sum()),per_world_gaps=848,
     observed_over_gap_count=int((gap>1e-12).sum()),observed_over_gap_pct=100*(gap>1e-12).mean(),observed_excess_ms=np.maximum(0,gap).sum()*1e3,
     observed_after_next_decision_pct=100*(gap+.0031>1e-12).mean()))
with (B/'audit/clock_sensitivity.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=s[0].keys());w.writeheader();w.writerows(s)
print(s[0],s[4])
