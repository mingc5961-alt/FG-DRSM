from binding import *
from analyze import frontier
rows=[]
def check(label,scene,value,expected,digits,n):
    rows.append(dict(anchor=label,scene=scene,computed=value,printed=expected,clusters=n,
                     matched=abs(value-expected)<.5*10**-digits+1e-10))
def front(df,metric,methods):
    vals=[]
    for method in methods:
        a=df[df.method==method].groupby(['cluster','workpoint'])[['risk_pct',metric]].mean()
        points=a.unstack().dropna(axis=1).mean().unstack(0).dropna()
        x=points.risk_pct.to_numpy();y=points[metric].to_numpy()
        ids=frontier(x,y)
        assert x[ids[0]]<=1.5<=x[ids[-1]]
        vals.append(np.interp(1.5,x[ids],y[ids]))
    return vals[0]-vals[1]
old=pd.read_csv(p.D/'module1_closed_loop/world_metrics.csv.gz')
old=old[(old.group=='all')&(old.calibration=='mixed')].copy()
old['method']=old.arm.map({p.PS:'L0',p.NAT:'L1'})
fine=pd.read_csv(T/'fine_wireless.csv.gz')
delay=pd.read_csv(T/'delay_wireless.csv.gz')
stats=json.loads((M/'E5/service_latency.json').read_bytes())['L0']
for key,val in [('P95',9.50),('P99',20.15)]:check('latency_ms '+key,'L0',stats[key],val,2,None)
for scene,risk433,g433,risk849,g849,g95,delta in [('R16',1.82,212.4,1.80,638.99,638.24,40.22),('M8',1.95,207.4,3.10,633.11,631.94,24.16)]:
    for b,r,g,n in [(433,risk433,g433,410),(849,risk849,g849,803)]:
        z=old.query('scene==@scene and budget==@b and method=="L0" and scale==1 and alpha==0.05')
        assert len(z)==48 and set(z.seed)==set(range(821100,821148)) and (z.scored==n).all()
        check(str(b)+' risk_pct',scene,z.risk_pct.mean(),r,2,len(z))
        check(str(b)+' zero_Mbps',scene,z.load_650_mbps.mean(),g,1 if b==433 else 2,len(z))
    z=delay[(delay.scene==scene)&(delay.method=='L0')&np.isclose(delay.delay_s,stats['P95']/1000)]
    assert len(z)==z.seed.nunique()==48
    check('849 P95_Mbps',scene,z.load_650_mbps.mean(),g95,2,len(z))
    z=pd.concat([old,fine],ignore_index=True).query('scene==@scene and budget==849').copy()
    z['cluster']=z.seed;z['workpoint']=z.alpha.astype(str)+'/'+z.scale.astype(str)
    check('Fig3 F-K Mbps',scene,front(z,'load_650_mbps',['L0','L1']),delta,2,48)
for scene,group,ref in [('R16','all',.335),('IDF_DS','revisit',.578)]:
    z=pd.concat([pd.read_csv(f,dtype={'workpoint':str,'cluster':str}) for f in sorted((T/'E1'/scene).glob('*/sim_bank/holds.csv.gz'))])
    z=z[z.subgroup==group]
    check('Fig2 F-K seconds '+group,scene,front(z,'effective_s',['T0','T1_2A']),ref,3,z.cluster.nunique())
a=pd.DataFrame(rows)
a.to_csv(D/'historical_anchors.csv',index=False)
print(a.to_string(index=False))
assert a.matched.all()
