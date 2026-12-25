from base import *
def collect(j):
    g,s=j
    f=cache/'pool'/f'{s}-{g}.npz';meta=f.with_suffix('.json')
    version=digest([sha(Path(__file__)),sha(base/'code/base.py'),sha(here/'inputs.csv'),read(v.worldfile(g,s).with_suffix('.json'))])
    if f.exists() and meta.exists() and read(meta)['v']==version and sha(f)==read(meta)['sha']:return read(meta)
    w,receipt=load(g,s);c,r=spec(g,s,'OPEN')
    r.update(world=w,memo=[],lifetimes={})
    a,e,_=v.simulate(c,str(s),r,.80,False)
    assert a['issued']==803 and len(r['memo'])==849
    z=defaultdict(list);last={}
    for u,t,pos,plan,branch,packet,mu,var,diag,_ in r['memo']:
        speed,rot=frame(packet);gap=t-last.get(u,t);last[u]=t
        group=int(p.core.group(packet))
        for k,tag in enumerate(tags):
            ix=slots(packet,tag)
            if not len(ix):continue
            x=packet[paths[k]][ix];b=packet['native']
            assert np.isfinite(x).all() and np.isfinite(b).all()
            delta=(x-b)@rot
            delta-=delta[:,:1,:].copy()
            ids=packet['donor_ids'][ix] if not k else np.full(len(ix),-1)
            if not k:assert min(ids)>=0
            a=np.zeros((8,21,3));a[:len(ix)]=delta
            z['resid'].append(a)
            z['ids'].append(np.pad(ids,(0,8-len(ix)),constant_values=-1))
            z['meta'].append([k,len(ix),group,speed,gap,u,t,s,int(g=='M8')])
    npfile(f,**{k:np.asarray(x) for k,x in z.items()})
    info=dict(v=version,sha=sha(f),rows=len(z['meta']),panel=g,seed=s,world=receipt['world'])
    save(meta,info)
    return info
if __name__=='__main__':
    init()
    jobs=list(itertools.product(P,DATA['pool']))
    out=[]
    for k,h in [(1,1),(4,5),(8,13),(16,29),(20,48)]:
        out+=batch('donor_pool',collect,jobs[len(out):h],k)
    assert len(set(x['world'] for x in out))==48
    table(cfg/'pool.csv',out)
    log('pool ready',sum(x['rows'] for x in out),'source groups')
