from e5base import *
import sys,inspect,textwrap
sys.path.insert(0,'/data/e14/e2')
sys.argv=['server','cache/flight','run']
import server as f
assert not any(f.missing())
# Extend the pinned ledger without changing its channel, timing or queue.
code=inspect.getsource(f.ledger).replace('bad=np.zeros','bler=np.zeros(len(mid));bad=np.zeros').replace('rate[allowed]=radio.goodput','rate[allowed],bler[allowed]=radio.goodput').replace('sh),mcs)[0]','sh),mcs)')
code=code.replace('            if idx==0:', '''            backlog=np.maximum(0.,offered-np.r_[0.,delivered[:-1]])
            frac=np.divide(np.minimum(backlog,cap),cap,out=(backlog>0).astype(float),where=cap>0)
            active=length*frac*use
            for key,x in dict(tx=active.sum(),lost=active[mis].sum(),bl=(active*bler[cell]).sum(),bf=(length*use*bler[cell]).sum()).items():
                key+=str(idx)
                sums[key]=sums.get(key,0.)+x
            if idx==0:''')
exec(code,vars(f))
code=inspect.getsource(f.one_day).split('            made=')[0]+'''
            raw=z['raw'][selector]
            assert np.isfinite(raw).all()
            np.testing.assert_array_equal(issue(raw,float(b['scale'])),h)
            for alpha in grid:
                h=issue(raw,alpha)
                made=[[types.SimpleNamespace(end=times[i],center=c[i],hold=h[i])
                   for i in np.flatnonzero(laps==k+1)] for k in range(len(parts))]
                a=ledger(u,parts,made,delay)
                if alpha==float(b['scale']):
                    compare(a['exclusive']/1e6/a['duration'],radio['net_mbps'])
                    orig=refs5[g,t,u,arm]
                    for key in a.keys() & orig.keys():compare(a[key],orig[key])
                rows.append(dict(panel=g,seed=t,unit=u,arm=arm,alpha=alpha,budget=0,mode='flight',split='exploratory',delay_ms=delay*1000,original=alpha==float(b['scale']),**measures(h[ok],life),**a))
    return rows
'''
import csv
f.refs5={(x['panel'],x['day'],x['unit'],x['arm']):x for x in csv.DictReader(open(os.environ['RESULT']+'/e2/per_flight.csv'))}
vars(f).update(issue=issue,grid=grid,measures=measures)
exec(code,vars(f))
def job(k):
 p='cache/flight/%s-%s.json'%k
 if Path(p+'.sha').exists():receipt(p);return 1
 r=f.one_day(k);assert len(r)==len(f.days[k[0]][k[1]])*245
 receipt(p,r);return 0
work(job,[(g,t) for g in f.days for t in f.days[g]],12)
