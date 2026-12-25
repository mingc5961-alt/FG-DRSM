"""Candidate-only deadline functions. No access to current or future truth."""
from base import *
from scipy.optimize import brentq
import inspect
m=p.m.m4
WIDTH=brentq(lambda z:float(m.power(np.array([z,0.])))-m.GAIN,0,1/16)
assert abs(float(m.power(np.array([0.,WIDTH])))-m.GAIN)<1e-9
frozen=geometry.frozen_q()
orig=geometry._issue
SIMPLE=('MIN','WQ','DISP')
KEYS=['group','reject','available','route','ne','first_mass','capped','eq','qdiff','oldback','minL','wq','disp']
def strata(k,n,group,speed,dt):
    return (k,n,group,int(np.searchsorted(cuts[k][0],speed)),int(round(dt,7)>cuts[k][1]))
@lru_cache(None)
def build_pool():
    global bins,meta,resid,ids,cuts
    z=defaultdict(list)
    for r in v.rows(cfg/'pool.csv'):
        f=cache/'pool'/(r['seed']+'-'+r['panel']+'.npz')
        assert sha(f)==r['sha']
        with np.load(f,allow_pickle=False) as d:
            for x in d.files:z[x].append(d[x])
    meta,resid,ids=[np.concatenate(z[x]) for x in ['meta','resid','ids']]
    assert set(meta[:,7])==set(DATA['pool'])
    for arr in [meta,resid,ids]:arr.flags.writeable=False
    bins=defaultdict(list);cuts=[]
    for k in (0,1):
        h=meta[meta[:,0]==k]
        cuts.append([np.quantile(h[:,3],[1/3,2/3]).tolist(),round(float(np.median(h[:,4])),7)])
    for j,(k,n,g,speed,dt,*_) in enumerate(meta):bins[strata(int(k),int(n),int(g),speed,dt)].append(j)
    return dict(thresholds=cuts,bins=len(bins),pool=sha(cfg/'pool.csv'),entries=len(meta))
def statistics(x,w):
    w=w/w.sum()
    u=np.einsum('i,ijk->jk',w,x)
    return (float(np.sqrt((w*np.mean(np.sum(x**2,axis=2),axis=1)).sum())),
            float(np.sqrt((w*np.mean(np.sum((x-u)**2,axis=2),axis=1)).sum())))
def change(c,br,identity,mode,rep=0):
    # Entire positive group stays unchanged if any requested source is unmatched.
    g,s,u,t,dt=identity
    speed,rot=frame(c);group=int(p.core.group(c))
    assert s not in DATA['pool']
    packet=c.copy();key={};pending=[]
    requested=[k for k in [0,1] if br!=('external','local')[k] and np.any(c[tags[k]+'_weights']>0)
               and mode not in (('SHUF_L',) if k==0 else ('SHUF_E',))]
    def skip(code):return c,dict(attempt=int(bool(requested)),matched=0,reason=code)
    if not requested:return skip('no_target')
    for k in requested:
        ix=slots(c,tags[k]);x=c[paths[k]][ix];w=c[tags[k]+'_weights'][ix]
        if mode=='DUP':
            if br=='native':return skip('no_selected')
            sel=int(br=='local');selix=slots(c,tags[sel])
            if not len(selix):return skip('no_selected')
            new=c[paths[sel]][np.resize(selix,len(ix))]
        else:
            candidates=bins.get(strata(k,len(ix),group,speed,dt),[])
            if not candidates:return skip('empty_bin')
            token=f'E6-v1/{rep}/{g}/{s}/{u}/{float(t).hex()}/{k}/'+','.join(map(str,ix.tolist()))
            offset=int.from_bytes(hashlib.sha256(token.encode()).digest()[:8],'big')%len(candidates)
            forbidden=set(c['donor_ids'][c['donor_weights']>0].tolist()) if not k else set()
            for i in range(len(candidates)):
                j=candidates[(offset+i)%len(candidates)]
                if meta[j,7]!=s and (k or not forbidden.intersection(ids[j,:len(ix)].tolist())):break
            else:return skip('same_donor')
            assert meta[j,0]==k and meta[j,1]==len(ix) and meta[j,2]==group
            new=c['native'][None]+resid[j,:len(ix)]@rot.T
            new[:,0]=c['native'][0]
            key['donor'+str(k)]=int(j)
        assert new.shape==x.shape and np.isfinite(new).all()
        packet[paths[k]]=c[paths[k]].copy();packet[paths[k]][ix]=new
        pending.append((x,new,w))
    for k,(x,y,w) in zip(requested,pending):
        for suffix,z in [('before',x),('after',y)]:
            mag,spread=statistics(z-c['native'][None],w)
            key[tags[k]+'_'+suffix+'_rms']=mag;key[tags[k]+'_'+suffix+'_spread']=spread
    return packet,dict(attempt=1,matched=1,reason='ok',**key)
def five(x,w,q):
    ix=np.argsort(x,kind='stable')
    return float(x[ix[np.searchsorted(w[ix].cumsum(),q)]])
def simple(c,plan,o,mu,var,needed,validate=False):
    z=m.build(c,plan,'dual',o.covariance)
    mass=[z['ne'][0]*np.exp(-z['cost'][0]/p.m.reference().tau),z['nl'][0]]
    xx=[];ww=[]
    for k in [0,1]:
        w=np.maximum(np.nan_to_num(c[tags[k]+'_weights']),0.)
        if mass[k]>0 and w.sum()>0:
            xx.append(c[paths[k]][w>0]);ww.append(mass[k]*w[w>0]/w.sum())
    if not xx:
        h=float(heads.physical(plan,mu,var))
        if validate:
            old,info=heads.simple(c,plan,o,h,.015,(32,32));assert info['fallback'] and old==h
        return {a:h for a in needed},dict(route=0,ne=0,oldback=1)
    x=np.concatenate(xx);w=np.concatenate(ww);w=w/w.max();w=w/w.sum()
    assert (w>0).all() and np.isfinite(x).all()
    dense=heads._dense(x)
    r={};info=dict(route=1,ne=float(1/(w@w)),nroute=len(w))
    if 'MIN' in needed or 'WQ' in needed:
        L=heads.lifetime(np.repeat(plan[None],len(w),axis=0),dense,(32,32))
        lo=float(L.min());q=five(L,w,.05);r.update(MIN=lo,WQ=q)
        info.update(first_mass=float(w[L==lo].sum()),capped=int((L==10.).sum()),eq=int(lo==q),minL=lo,wq=q)
        back=info['ne']<2
        old=float(heads.physical(plan,mu,var)) if back else five(L,w,.015)
        info.update(oldback=int(back),qdiff=int(old!=q))
        if validate:
            h,old_info=heads.simple(c,plan,o,heads.physical(plan,mu,var),.015,(32,32))
            assert h==old and old_info['fallback']==back and np.array_equal(old_info['candidate_L'],L)
            np.testing.assert_allclose(w,np.array(old_info['weights'])/sum(old_info['weights']),rtol=1e-13)
    if 'DISP' in needed:
        dev=(m.direction(dense)-m.direction(heads._dense(plan[None])))/WIDTH
        mean=np.einsum('i,ijk->jk',w,dev)
        tr=np.einsum('i,ijk,ijk->j',w,dev-mean,dev-mean)
        mask=np.linalg.norm(mean,axis=1)+np.sqrt(np.maximum(tr,0))>=1
        h=max(0,int(mask.argmax())-1)/50 if mask.any() else 10.
        r['DISP']=info['disp']=h
    return r,info
def new_sign(c,plan,o,mu,var,q):
    A,_,S=p.core.matrices(c,plan,o.covariance,mu,var,True)
    h=m.issue_values(np.zeros((1,len(plan),2)),A[None],(q*q*S)[None],1.)[0]
    return float(heads.duration(h,1.))
def issue(row,c,plan,obs,mu,var,choice):
    br=str(choice);g,s,u,dt=row['e6_id'];ident=(g,s,u,obs.t,dt)
    group=int(p.core.group(c));pe=bool(np.any(c['donor_weights']>0));pl=bool(np.any(c['local_weights']>0))
    rej=int(pe and br!='external')+2*int(pl and br!='local')
    names=row['methods'];qs=row['qs'];h={};info=dict(group=group,reject=rej,available=int(pe)+2*int(pl))
    diag={}
    for arm in names:
        if arm in SIMPLE:continue
        rule={'geom':arm,'geom_q':qs.get(arm)}
        if arm in ['F','SEL','NOE']:
            h[arm]=float(orig(rule,c,plan,obs,mu,var,choice)[0])
            continue
        if arm=='SEL_KEEP':
            if not rej:h[arm]=h['F'];continue
            pkt=geometry._evidence(c,br,'SEL')
            if br=='external':
                pkt.update(donor_paths_bias=c['donor_paths_bias'],external_with_bias=c['external_with_bias'])
        else:
            rep=int(arm[-1]) if arm[-1].isdigit() else 0
            pkt,d=change(c,br,ident,arm,rep)
            diag[arm]=d
        q=qs.get(arm,frozen)[group]
        if pkt is c and 'F' in h and q==frozen[group]:h[arm]=h['F']
        else:h[arm]=new_sign(pkt,plan,obs,mu,var,q)
    sl=[a for a in names if a in SIMPLE]
    if sl:
        values,detail=simple(c,plan,obs,mu,var,sl,row.get('validate',False))
        for a in sl:h[a]=values[a]
        info.update(detail)
    assert all(math.isfinite(vv) for vv in h.values())
    return h[names[0]],dict(raws=h,mechanism=info,matches=diag)
geometry._issue=issue
geometry.install()
wrapped_buy=heads.Head.buy
def buy(self,u,o):
    if 'methods' in self.r:
        last=self.r.setdefault('last_t',{})
        dt=o.t-last.get(u,o.t);last[u]=o.t
        self.r['e6_id']=(self.r['panel'],self.r['seed'],int(u),dt)
    return wrapped_buy(self,u,o)
heads.Head.buy=buy
def setup():
    init()
    info=build_pool()
    seal(cfg/'strata.json',info)
def sig():
    return digest([sha(base/'code'/q) for q in ('base.py','methods.py','evaluate.py')]+[sha(cfg/'strata.json'),sha(here/'inputs.csv')])
