"""Collect the pre-existing studies; keep the two TEST cohorts separate."""
from metrics5 import pd,np,interval,weights,save,os,Path,sha,write
h=Path(os.environ['H'])/'new/study'
run02=Path(os.environ['OUT'])
e13=Path('/data/E13_recal/results')
old=Path('/data/e14-results/v01')
parents={}
def load(p,**kw):
    parents[str(p)]=sha(p)
    return pd.read_csv(p,**kw)
def paired(f,o):
    assert list(f.seed)==list(o.seed) and len(f)==192
    w=weights(192)
    out={}
    for m,key,c in [('T_ms','effective',1000),('R_pp','events',100)]:
        def total(y):
            return (w@y[key].to_numpy(float))*c/(w@y['issued'].to_numpy(float))
        r=interval(total(f)-total(o))
        for name in ['value','lo','hi']:out[m+'_'+name]=r[name]
    return out
x=load(run02/'evaluation.csv',usecols='block arm seed mode panel scale issued events effective prefix_hash centers'.split())
x=x[(x.block=='B1_MAIN')&(x['mode']=='OPEN')&x.arm.isin(['F','SE','SL','K','CQR'])].copy()
assert len(x)==192*2*5
x.seed=x.seed.astype(int)
assert (x.groupby(['panel','seed'])[['centers','prefix_hash']].nunique()==1).all().all()
n=load(h/'results/test_index.csv')
n=n[n['mode']=='OPEN'].copy()
assert len(n)==192*2*3 and set(n.status)=={'OK'}
anchor=x[x.arm=='F'].merge(n[n.arm=='F'],on=['panel','seed'],suffixes=('_x','_y'))
assert len(anchor)==384
for k in ['events','prefix_hash','centers','issued']:
    assert anchor[k+'_x'].eq(anchor[k+'_y']).all()
np.testing.assert_allclose(anchor.effective_x,anchor.effective_y,rtol=0,atol=1e-7)
assert (n.groupby(['panel','seed']).prefix_hash.nunique()==1).all()
d=pd.concat([x,n[n.arm!='F'][['panel','seed','arm','scale','issued','events','effective']]],ignore_index=True)
stats=[];comparisons=[]
for panel,g in d.groupby('panel'):
    f=g[g.arm=='F'].sort_values('seed')
    for a,y in g.groupby('arm'):
        y=y.sort_values('seed')
        assert y.seed.tolist()==list(range(9624000,9624192)) and y.issued.eq(803).all()
        w=weights(192)
        rec=dict(panel=panel,arm=a,alpha=y.scale.iloc[0],same_center_as_F=a not in ('C4-81','C7-81'))
        for k,key,m in [('T_s','effective',1),('R_pct','events',100)]:
            r=interval(m*(w@y[key].to_numpy(float))/(w@y.issued.to_numpy(float)))
            rec.update({k+'_'+z:r[z] for z in ['value','lo','hi','upper']})
        stats.append(rec)
        if a!='F':comparisons.append(dict(panel=panel,other=a,**paired(f,y)))
save('historical_849',stats);save('historical_849_pairs',comparisons)
z=load(e13/'test.csv')
z=z[(z['mode']=='OPEN')&(z.subset=='all')].copy()
assert len(z)==192*2*5 and (z.groupby(['panel','seed'])[['centers','prefix_hash']].nunique()==1).all().all()
p=load(e13/'test-pairs.csv')
p=p[(p['mode']=='OPEN')&(p.subset=='all')&p.metric.isin(['T_s','R_pct'])]
assert len(p)==16 and p.both_check_pass.all()
for (panel,a),y in z[z.arm!='F'].groupby(['panel','arm']):
    f=z[(z.panel==panel)&(z.arm=='F')].sort_values('seed')
    v=paired(f,y.sort_values('seed'))
    for m,tag,c in [('T_s','T_ms',1000),('R_pct','R_pp',1)]:
        val=p[(p.panel==panel)&(p.right==a)&(p.metric==m)].value.item()
        assert abs(v[tag+'_value']-c*val)<1e-7
save('recalibrated_pairs',p)
save('original_joint_tests',load(e13/'test-joint.csv'))
fixed=load(old/'sim/fixed-pairs.csv')
save('mechanism_fixed',fixed[(fixed['mode']=='OPEN')&fixed.metric.isin(['T_s','R_pct','d_s'])])
for src,dst in [('summary','flight'),('paired_F_minus_other','flight_pairs')]:
    y=load(old/f'e2/{src}.csv')
    save(dst,y[y.metric.isin(['R_pct','T_s'])])
day=load(old/'e2/per_day.csv')
assert day[day.arm=='F'].flights.sum()==199 and len(day[day.arm=='F'])==25
for (g,a),q in day.groupby(['panel','arm']):
    comp=pd.read_csv('results/flight.csv')
    for k,num,scale in [('R_pct','events',100),('T_s','effective',1)]:
        val=comp[(comp.panel==g)&(comp.arm==a)&(comp.metric==k)].estimate.item()
        assert abs(val-scale*q[num].sum()/q.eligible.sum())<1e-8
prev=load(Path(os.environ['E5'])/'results/formal_pairs.csv')
prev=prev[(prev['mode']=='OPEN')&(prev.task=='T_s')&(prev.metric=='T_s')&prev.target.isin([1.,1.5])]
save('previous_four_gate_pairs',prev)
write('config/evidence_inputs.json',parents,True)
print('Verified historical common inputs, recalibration contrasts and 199 flight replays.')
