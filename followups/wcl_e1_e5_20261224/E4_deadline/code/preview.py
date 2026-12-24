"""Early release of the prespecified F/CQR subset at the primary risk ceiling."""
from analyze import *
from summary import contrasts
lock=read('config/first-CHECK.json')
assert lock['data_sha']==sha('results/first_CHECK.csv') and lock['protocol']==protocol
t=plan['primary_target_pct']
subset=[r for r in lock['rows'] if r['target']==t and r['arm'] in ('F','CQR')]
assert len(subset)==2*len(budgets)
want={b:{} for b in budgets}
for r in subset:
    if r['status']=='checked':want[r['budget']][r['arm']]={r['alpha']}
fill('TEST',want,int(os.getenv('DEADLINE_WORKERS','4')))
x=collect('TEST',want)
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
save('preview_TEST',s)
save('preview_pairs',contrasts(s,x,['F','CQR']))
print('Verified 18 F/CQR primary-target comparisons')
