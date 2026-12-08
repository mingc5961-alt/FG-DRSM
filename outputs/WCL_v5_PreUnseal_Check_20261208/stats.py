from workpoints import *
from analyze import frontier
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
info=json.loads((D/'fit_info.json').read_bytes()); cuts=info['external_default_grid_indices']
MET=['risk_pct','use_s','U_s','d_over_L','O_s','positive_O_p95_s','zero_pct']
targets=[1.,3.,5.,'frozen_5']
def collect(scene,kind='val'):
    files=sorted((D/'holds').glob(f'{kind}-{scene}-*.npz')); chunks=[]
    for p in files:
        z=loadp(p);n=len(z['key']);assert all(z['key']!='')
        z['cluster']=np.repeat(str(z['day']),n);z['unit']=np.repeat(p.stem.split('-')[2],n)
        chunks.append(z)
    return {k:np.concatenate([z[k] for z in chunks],axis=1 if k in base+['own','common','native_phys'] else 0)
            for k in chunks[0] if k not in ('day','donors')}
def sample(cluster):
    c,idx=np.unique(cluster,return_inverse=True);g=len(c)
    rng=np.random.default_rng(12082026);order=rng.integers(g,size=(4000,g))
    weights=(order[:,:,None]==np.arange(g)).sum(1)
    full=np.vstack([np.ones(g,int),weights]); unique,inv=np.unique(full,axis=0,return_inverse=True)
    return idx,unique,inv
def edge_all(X,Y):
    # One convex envelope per resample, with no extrapolation beyond its support.
    B,K=X.shape; ret=np.full((B,3,3),np.nan)
    for b,(x,y) in enumerate(zip(X,Y)):
        if not np.isfinite(x).all():continue
        h=np.array(frontier(x,y));xx=x[h]
        for j,t in enumerate((1.,3.,5.)):
            k=xx.searchsorted(t-1e-11)
            if k<len(h) and abs(xx[k]-t)<1e-9: ret[b,j]=[h[k],h[k],0]
            elif 0<k<len(h) and xx[k-1]<t<xx[k]:
                ret[b,j]=[h[k-1],h[k],(t-xx[k-1])/(xx[k]-xx[k-1])]
    return ret
def one(d,L,idx,ws,inv,fix):
    groups=ws.shape[1];ks,n=d.shape;ng=np.bincount(idx,minlength=groups)
    tot=ws@ng; nz=ws@np.bincount(idx[L>0],minlength=groups);N=len(ws)
    parts=[]; cum=[]; positive=[]
    for i in range(groups):
        sel=idx==i;ds=d[:,sel];ls=L[sel];late=np.maximum(ds-ls,0);valid=ls>0
        parts.append(np.stack([(late>1e-8).sum(1)*100,np.minimum(ds,ls).sum(1),np.maximum(ls-ds,0).sum(1),
                     (ds[:,valid]/ls[valid]).sum(1),late.sum(1),(ds==0).sum(1)*100],axis=-1))
        bins=np.rint(late*50).astype(int);codes=bins+np.arange(ks)[:,None]*501
        hist=np.bincount(codes.ravel(),minlength=ks*501).reshape(ks,501);hist[:,0]=0
        cum.append(hist.cumsum(1));positive.append(hist.sum(1))
    with np.errstate(invalid='ignore',divide='ignore'):
        vals=(ws@np.array(parts).reshape(groups,-1)).reshape(N,ks,6)/tot[:,None,None]
        vals[:,:,3]*=np.divide(tot,nz,out=np.full(N,np.nan),where=nz>0)[:,None]
    ed=edge_all(vals[:,:,0],vals[:,:,1]);eq=np.full((N,1,3),np.nan)
    if fix>=0:eq[:,:,0:2]=fix;eq[:,:,2]=0
    ed=np.concatenate([ed,eq],axis=1);res=np.full((N,4,7),np.nan)
    pos=ws@np.array(positive);cdf=np.array(cum);bb=np.arange(N)
    for j in range(4):
        supported=np.isfinite(ed[:,j,2]);ij=np.nan_to_num(ed[:,j,:2]).astype(int)
        l,r=ij.T; w=np.nan_to_num(ed[:,j,2]);v=(1-w[:,None])*vals[bb,l]+w[:,None]*vals[bb,r]
        res[:,j,[0,1,2,3,4,6]]=v
        need=.95*((1-w)*pos[bb,l]+w*pos[bb,r]);lo=np.zeros(N,int);hi=np.full(N,500)
        for _ in range(9):
            mid=(lo+hi)//2
            c1=np.einsum('bg,gb->b',ws,cdf[:,l,mid]);c2=np.einsum('bg,gb->b',ws,cdf[:,r,mid])
            ok=(1-w)*c1+w*c2+1e-10>=need
            hi=np.where(ok,mid,hi);lo=np.where(ok,lo,mid+1)
        res[:,j,5]=np.where(need>0,hi/50,np.nan)
        res[~supported,j]=np.nan
    return res[inv],vals[inv[0]],ed[inv[0]]
def fixidx(arm):
    if arm in cuts:return cuts[arm]
    return int(np.flatnonzero(np.isclose(SCALES,1))[0]) if arm==base[8] else 3
def interval(x):
    # Conservative rank bounds accounting for unsupported bootstrap draws.
    n=len(x);finite=x[np.isfinite(x)];missing=n-len(finite);k=int(.025*n)
    if not len(finite):return np.nan,np.nan
    f=np.sort(finite)
    return (f[k-missing] if missing<=k else -np.inf,f[n-k-1] if n-k-1<len(f) else np.inf)
def bundle(z,scene,rules=None):
    groups=['all','straight','moderate','strong'] if rules is None else rules
    for g in groups:
        bins=np.digitize(z['bend'],info['bend_tertiles_deg']);ix={'all':np.ones(len(bins),bool),'straight':bins==0,'moderate':bins==1,'strong':bins==2,'revisit':z['rv'].astype(bool)}[g]
        if ix.sum():yield g,ix
def main():
    tab=[];cur=[];points=[];remote=[];lodo=[];fig,axes=plt.subplots(2,2,figsize=(13,9))
    for scene,ax in zip(['R16','M8','AMOVFLY','IDF_DS'],axes.flat):
        z=collect(scene);L=z['L'];assert len(set(z['key']))==len(L)
        if scene=='AMOVFLY':assert len(L)==2891 and len(set(z['cluster']))==13
        if scene=='IDF_DS':assert len(L)==1995 and z['rv'].sum()==751
        for g,sel in bundle(z,scene,['all','straight','moderate','strong']+(['revisit'] if scene=='IDF_DS' else [])):
            ix,ws,inv=sample(z['cluster'][sel]);res={}; rowcount=sel.sum()
            for arm in base:
                rr,vals,_=one(z[arm][:,sel],L[sel],ix,ws,inv,fixidx(arm));res[arm]=rr
                if g=='all':
                    xx,yy=vals[:,0],vals[:,1]; h=frontier(xx,yy)
                    for k,(x,y) in enumerate(zip(xx,yy)):points.append(dict(panel=scene,method=arm,index=k,risk_pct=x,use_s=y,nondominated_hull=k in h))
                    risk_grid=np.unique(np.r_[xx[h],np.linspace(xx[h[0]],xx[h[-1]],800)])
                    line,=ax.plot(risk_grid,np.interp(risk_grid,xx[h],yy[h]),label=arm,lw=1.6);ax.scatter(xx,yy,s=5,alpha=.28,color=line.get_color())
            for arm,rr in res.items():
                for j,target in enumerate(targets):
                    row=dict(panel=scene,stratum=g,n=int(rowcount),clusters=ws.shape[1],method=arm,target=target,valid_pair_pct=100*np.isfinite((res[base[0]]-rr)[1:,j,0]).mean())
                    for k,metric in enumerate(MET):
                        row[metric]=rr[0,j,k];diff=res[base[0]][:,j,k]-rr[:,j,k];row['ps_minus_'+metric]=diff[0]
                        abs_lo,abs_hi=interval(rr[1:,j,k]) if np.isfinite(rr[0,j,k]) else (np.nan,np.nan)
                        row[metric+'_lo']=abs_lo;row[metric+'_hi']=abs_hi
                        lo,hi=interval(diff[1:]) if np.isfinite(diff[0]) else (np.nan,np.nan)
                        row[metric+'_delta_lo']=lo;row[metric+'_delta_hi']=hi
                    tab.append(row)
        ax.set_xscale('symlog',linthresh=5);ax.set_xticks([0,1,3,5,10,30,100],labels=['0','1','3','5','10','30','100'])
        ax.set(xlabel='Measured expiry risk (%)',ylabel='Effective use (s)',title=scene,xlim=(0,100));ax.grid(alpha=.2)
        for u in ['ALL',*np.unique(z['unit'])]:
            mask=np.ones(len(L),bool) if u=='ALL' else z['unit']==u
            for arm,key in [('1Hz IMM','hz'),('sparse IMM','imm'),('FG-DSRM IMM','geo')]:
                vals=z[key][mask].mean(0);remote.append(dict(panel=scene,unit=u,n=int(mask.sum()),arm=arm,position_3s=vals[0],angle_3s=vals[1],beam_pass_3s_pct=vals[2],L_s=vals[3]))
        if scene in ('AMOVFLY','IDF_DS'):
            zz=collect(scene,'lodo');np.testing.assert_array_equal(z['key'],zz['key'])
            nd={u:len(loadp(f)['donors']) for f in (D/'holds').glob(f'lodo-{scene}-*.npz') for u in [f.stem.split('-')[2]]}
            for day in ['ALL',*np.unique(z['cluster'])]:
                mask=np.ones(len(L),bool) if day=='ALL' else z['cluster']==day
                for arm,geo,own,common,src in [('IMM-Native',z['imm'],z['native_phys'],z[base[1]],np.zeros(len(L),int)),('sim_bank',z['geo'],z[base[0]],z[base[0]],z['src']),('real_bank',zz['geo'],zz['own'],zz['common'],zz['src'])]:
                    v=geo[mask].mean(0)
                    for view,ds,life in [('own',own,geo[:,3]),('same_sim_old',common,L)]:
                        x=100*(ds[:,mask]>life[mask]+1e-8).mean(1);y=np.minimum(ds[:,mask],life[mask]).mean(1);ee=edge_all(x[None],y[None])[0]
                        donors=[nd[u] for u in np.unique(z['unit'][mask])]
                        for j,tgt in [(0,1),(2,5)]:
                            e=ee[j];use=risk=np.nan
                            if np.isfinite(e).all():
                                a,b,w=e;use=(1-w)*y[int(a)]+w*y[int(b)];risk=(1-w)*x[int(a)]+w*x[int(b)]
                            lodo.append(dict(panel=scene,day=day,arm=arm,center_for_deadline=view,n=int(mask.sum()),donors_min=min(donors) if arm=='real_bank' else (16384 if arm=='sim_bank' else 0),donors_max=max(donors) if arm=='real_bank' else (16384 if arm=='sim_bank' else 0),tube_hit_pct=100*np.mean((src[mask]%2)>0),position_3s=v[0],angle_3s=v[1],L_s=v[3],scored_center_L_s=life[mask].mean(),target=tgt,risk_pct=risk,use_s=use))
        print('stats',scene,flush=True)
    handles,labels=axes.flat[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=3);fig.tight_layout(rect=[0,.10,1,1]);fig.savefig(D/'deadline_frontiers.png',dpi=180);plt.close(fig)
    for name,rows in [('deadline_equal_risk',tab),('deadline_frontier_points',points),('real_bank_lodo',lodo),('remote_id_upper_bound',remote)]:
        pd.DataFrame(rows).to_csv(D/(name+'.csv'),index=False)
if __name__=='__main__':main()

