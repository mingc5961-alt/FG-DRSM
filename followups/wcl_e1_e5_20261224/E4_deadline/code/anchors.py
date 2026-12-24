"""Interim readout at the two historical reference budgets using the new OPEN gates."""
from analyze import *
import summary
lock=read('config/first-CHECK.json')
assert lock['data_sha']==sha('results/first_CHECK.csv') and lock['protocol']==protocol
summary.B=[433,849]
names=arms[:-1]
t=plan['primary_target_pct']
subset=[r for r in lock['rows'] if r['target']==t and r['arm'] in names and r['budget'] in summary.B]
assert len(subset)==8
want={b:{} for b in summary.B}
for r in subset:
    if r['status']=='checked':want[r['budget']][r['arm']]={r['alpha']}
x=collect('TEST',want)
assert set(x.source)=={'E5'}
rows=[]
for r in subset:
    a,b,k=r['arm'],r['budget'],r['alpha']
    if r['status']!='checked':
        rows.extend(dict(r,panel=g,qualified=False,cell_pass=False) for g in panels)
        continue
    tab=[]
    for g in panels:
        q=x[(x.panel==g)&(x.arm==a)&(x.budget==b)]
        assert q.seed.tolist()==list(seeds('TEST'))
        z=estimates(q)
        tab.append(dict(r,panel=g,cell_pass=passrisk(z,t),**z))
    ok=all(q['cell_pass'] for q in tab)
    rows.extend(dict(q,status='qualified' if ok else 'TEST_failed',qualified=ok) for q in tab)
s=pd.DataFrame(rows)
p=summary.contrasts(s,x,names)
assert len(p)==12
save('anchor_TEST',s)
save('anchor_pairs',p)
print(s[['arm','budget','panel','alpha','T_s','R_pct','R_pct_upper','qualified']].to_string(index=False))
print(p[['panel','budget','other','comparable','delta_ms','delta_ms_lo','delta_ms_hi','relative_pct']].to_string(index=False))
