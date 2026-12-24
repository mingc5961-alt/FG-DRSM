from metrics5 import *
def frontier(r,g):
 # sort high service first, with low risk first for ties
 order=np.lexsort((r,-g),axis=1)
 x,y=[np.take_along_axis(z,order,1) for z in (r,g)]
 keep=x<np.minimum.accumulate(np.column_stack([np.full(len(x),np.inf),x[:,:-1]]),axis=1)
 return x,y,keep
def interpolate(z,t):
 x,y,keep=z
 a=np.where(keep&(y<=t),y,-np.inf).argmax(1)
 b=np.where(keep&(y>=t),y,np.inf).argmin(1)
 j=np.arange(len(a))
 l,h=y[j,a],y[j,b]
 ok=(l<=t)&(h>=t)&keep[j,a]&keep[j,b]
 v=x[j,a]+(x[j,b]-x[j,a])*np.divide(t-l,h-l,out=np.zeros_like(l),where=h!=l)
 return np.where(ok,v,np.nan)
def analyze(frame):
 dom=[];pareto=[];risk=[];same=[];segments=[]
 for (sp,g,b,mode),group in frame.groupby(['split','panel','budget','mode']):
  meta=dict(split=sp,panel=g,budget=b,mode=mode)
  for metric in (['T_s'] if mode=='OPEN' else ['T_s','G_loaded','G_full']+(['G_exclusive','G_exclusive_full'] if not b else [])):
   h=dict(meta,metric=metric);arms={}
   for a,y in group.groupby('arm'):
    y=y.sort_values('alpha');r=y.R.values;v=y[metric].values
    for i,(_,row) in enumerate(y.iterrows()):
     def better(q):return q[(q.R<=r[i])&(q[metric]>=v[i])&((q.R<r[i])|(q[metric]>v[i]))]
     own=better(y).empty
     d=better(group[group.arm.isin(['F','CQR'])])
     z=dict(h,arm=a,alpha=row.alpha,R=r[i],performance=v[i],own=own,FC_front=d.empty,global_front=better(group).empty,dominators=','.join(sorted(d.arm.unique())))
     dom.append(z)
     if own:pareto.append(z)
    if not b:
     for eps in cfg['epsilon']:
      u=y[y.R<=eps].sort_values([metric,'R','alpha'],ascending=[False,True,True])
      risk.append(dict(h,arm=a,target=eps,**(dict(status='infeasible') if u.empty else dict(status='exploratory',alpha=u.iloc[0].alpha,R=u.iloc[0].R,upper=u.iloc[0].R_upper,value=u.iloc[0][metric]))))
    arms[a]=y
   f,c=arms['F'],arms['CQR'];lo=max(f.R.min(),c.R.min());hi=min(f.R.max(),c.R.max())
   prev=None
   levels=sorted(set(f.R)|set(c.R))
   for j,l in enumerate(levels):
    delta=np.nan;winner='unsupported'
    if lo<=l<=hi:
     delta=f[f.R<=l][metric].max()-c[c.R<=l][metric].max()
     winner='F' if delta>0 else 'CQR' if delta<0 else 'tie'
    segments.append(dict(h,lower=l,next_grid=levels[j+1] if j+1<len(levels) else None,support_min=lo,support_max=hi,point_leader=winner,delta=delta,switch=prev in ['F','CQR'] and winner in ['F','CQR'] and winner!=prev))
    prev=winner
 save('pareto_frontier',pareto);save('pareto_dominance',dom);save('grid_intervals',segments);save('flight_equal_risk',risk)
def flightboot():
 x=load('flight');pairs=[];same=[];bounds=[]
 for g,y in x.groupby('panel'):
  arms={}
  for a,u in y.groupby('arm'):
   z=[calc(t) for _,t in u.groupby('alpha')]
   arms[a]={k:np.stack([q[k] for q in z],1) for k in ('R','G_full','G_loaded','T_s','G_exclusive','G_exclusive_full')}
  for m in ['G_full','G_loaded','G_exclusive_full','G_exclusive','T_s']:
   fs={};best={}
   for a,z in arms.items():
    r=z['R'];v=z[m]
    fs[a]=frontier(r,v)
    for eps in cfg['epsilon']:
     j=np.where(r<=eps,v,-np.inf).argmax(1);i=np.arange(len(j))
     best[a,eps]=np.where(r[i,j]<=eps,v[i,j],np.nan)
   for a,z in arms.items():
    if a=='F':continue
    for eps in cfg['epsilon']:
     d=best['F',eps]-best[a,eps]
     pairs.append(dict(split='exploratory',panel=g,task=m,metric=m,target=eps,baseline=a,F=best['F',eps][0],other=best[a,eps][0],**interval(d)))
   if m=='T_s':continue
   lo=max(v[1][0,v[2][0]].min() for v in fs.values());hi=min(v[1][0,v[2][0]].max() for v in fs.values())
   bounds.append(dict(panel=g,metric=m,lower=lo,upper=hi,supported=lo<=hi))
   if lo>hi:continue
   for t in np.linspace(lo,hi,5):
    q={a:interpolate(v,t) for a,v in fs.items()};ok=np.isfinite(list(q.values())).all(axis=0)
    for a,v in q.items():
     if a=='F':continue
     d=np.where(ok,q['F']-v,np.nan)
     same.append(dict(split='exploratory',panel=g,metric=m,target=t,baseline=a,F=q['F'][0],other=v[0],relative_pct=100*d[0]/v[0] if v[0] else None,**interval(d)))
 save('flight_risk_pairs',pairs);save('flight_service_support',bounds)
 save('flight_service_pairs',same or pd.DataFrame(columns=['panel','metric','target','baseline','value']))
if __name__=='__main__':
 analyze(pd.read_csv('results/flight_shared_frontier.csv'));flightboot()
