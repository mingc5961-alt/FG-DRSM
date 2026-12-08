from model import *
import pandas as pd,json
w=closed.world_for('R16',819963)
trace=pd.read_csv(OUT.parent/'V3融合验证_20261207/radio/runs/R16-819963-fixed849-earlierCenterNewHead.csv.gz')
a=[Track() for _ in range(16)];b=[Track() for _ in range(16)]
for v in a:v.fast_memory=True
for v in b:v.fast_memory=False
n=0
for r in trace.itertuples():
    obs=w.observe(r.uid,float(closed.SLOTS[r.tick]+closed.COST))
    plans,name,c=a[r.uid].paid(obs)
    assert name==r.choice and closed.signature(plans[0])==r.center_hash,(r.uid,r.tick)
    if r.uid<4:
        n+=1
        other,_,z=b[r.uid].paid(obs)
        for plan,p in zip(plans,other):np.testing.assert_array_equal(plan,p)
        for k in c:np.testing.assert_allclose(c[k],z[k],rtol=0,atol=1e-12,equal_nan=True)
(OUT/'memo_audit.json').write_text(json.dumps(dict(exact_archived_centers=len(trace),both_centers_and_tube_sources=n)),encoding='utf8')
