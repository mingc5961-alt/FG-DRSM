"""FIT-only feasibility. Importing pilot verifies its cached historical TUNE receipts first."""
from e6_reference import v, here, R, C, load, np, time, resource, Path
import heads
from collections import Counter
def simple_diagnostic(b):
    # Mirror the frozen Q path ensemble. Do not pass evaluation labels into a rule.
    life=np.asarray(b['candidate_L']); w=np.asarray(b['weights'])
    if not len(life):
        assert b['fallback']
        return Counter(no_route=1)
    assert np.isfinite(life).all() and (w>0).all() and len(life)==len(w)
    ix=np.argsort(life,kind='stable')
    w=w/w.max();w/=w.sum()
    def emp(q):return life[ix[np.searchsorted(w[ix].cumsum(),q)]]
    assert b['fallback']==(1/(w@w)<2)
    if not b['fallback']:assert emp(.015)==b['raw']
    return Counter(route=1,q_fallback_with_route=int(b['fallback']),wq_eq_min=int(emp(.05)==life.min()),
                   q_wq_raw_differ=int(emp(.05)!=b['raw']),quantile_diff_without_fallback=int(not b['fallback'] and emp(.015)!=emp(.05)))
def probe(g,s,m):
    f=here/'dev'/f'{g}-{s}-{m}.json'
    assert s in v.DESIGN['seeds']['FIT']
    w,meta=load(g,s)
    tag=v.digest([v.sha(Path(__file__)),v.sha(here/'e6_reference.py'),meta,v.codehash(),v.sha(R/'code/geometry.py'),C])
    if f.exists():
        cached=v.read(f); assert tag==cached['version'] and cached['digest']==v.digest(cached['row'])
        print('verified FIT cache',f.name);return
    print('FIT begin',f.name)
    mem=[];life={};timings={}
    def simulate(a):
        c=dict(panel=g,arm='Q' if a=='Q' else 'F',mode=m,budget='849',aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
        r=v.config(c,C);r.update(world=w,diagnostics=True)
        if a in ['F','SEL','NOE']:r.update(geom=a)
        if m=='OPEN' and a!='plain':r.update(memo=mem,lifetimes=life)
        t=time.monotonic()
        out,ev,_=v.simulate(c,str(s),r,.35 if a=='Q' else .80,False)
        timings[a]=time.monotonic()-t
        assert len(ev)==849 and out['issued']==out['eligible']==803
        assert all(('L' in z)==(i<803) for i,z in enumerate(ev))
        return out,ev
    a,e=simulate('F')
    counts=Counter()
    for arm in (['plain','SEL','NOE','Q'] if m=='OPEN' else ['plain']):
        b,z=simulate(arm)
        for key in ['prefix_hash','centers','issued','eligible']:assert a[key]==b[key]
        if arm=='plain':assert (a['effective'],a['events'])==(b['effective'],b['events'])
        for j,(x,y) in enumerate(zip(e,z)):
            for k in ['uid','t','input_sha','prefix','center','branch','L']:
                assert x.get(k)==y.get(k),k
            if arm=='plain' or (arm=='NOE' and not x['rejected_e']):
                assert x['d']==y['d'] and x['raw']==y['raw']
            if arm=='Q' and j<803:counts.update(simple_diagnostic({k:y[k] for k in ['candidate_L','weights','fallback','raw']}))
    if m=='OPEN':
        assert len(mem)==849 and counts['no_route']+counts['route']==803
        for j,(u,t,position,plan,branch,pack,mu,var,diag,preds) in enumerate(mem):
            assert t==e[j]['t'] and u==e[j]['uid'] and diag['prefix']==e[j]['prefix']
            assert np.array_equal(plan.shape,(21,3))
            for k in ['donor','local']:
                mask=pack[k+'_weights']>0
                paths=pack['donor_paths_bias' if k=='donor' else 'local_paths'][mask]
                assert np.isfinite(paths).all() and paths.shape[1:]==(21,3)
                if j<803:counts[k+'_positive_slots']+=len(paths)
    row=dict(split='FIT',panel=g,seed=s,mode=m,windows=803,profile_s=timings,rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
             prefix_hash=a['prefix_hash'],centers=a['centers'],world=meta['world'],diagnostics=dict(counts))
    v.save(f,dict(version=tag,row=row,digest=v.digest(row)))
    print('FIT passed',f.name,timings,dict(counts))
for s in (9623000,9623001):
    for p in ('R16','M8'):
        for m in ('OPEN','EDF'):probe(p,s,m)
print('FIT PROBE COMPLETE')
