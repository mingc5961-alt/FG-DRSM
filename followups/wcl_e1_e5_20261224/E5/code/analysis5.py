from metrics5 import *
import sys
stage=sys.argv[1]
def points(rows):
 p={}
 for b in [849,433]:
  p[str(b)]={}
  for a,k in zip(cfg['arms'],[.8,.7,.9,1.4,.8]):
   values={k}
   if b==433 and a in ['CQR','K']:values.add(.25 if a=='CQR' else .4)
   values.update(x['alpha'] for x in rows if x['arm']==a and x['budget']==b and x.get('alpha') and x.get('passed',True))
   p[str(b)][a]=sorted(values)
 return p
def choose():
 rows=[];targets={}
 for b,y in s.groupby('budget'):
  tab=[]
  for (a,k),u in y.groupby(['arm','alpha']):
   o=u[u['mode']=='OPEN'];e=u[u['mode']=='EDF'];assert len(o)==len(e)==2
   tab.append(dict(arm=a,alpha=k,r=u.R.max(),er=e.R.max(),T_s=o.T_s.mean(),G_loaded=e.G_loaded.mean(),G_full=e.G_full.mean(),min_loaded=e.G_loaded.min(),min_full=e.G_full.min()))
  t=pd.DataFrame(tab);z=t.groupby('arm').min_full
  lo,hi=z.min().max(),z.max().min()
  targets[str(b)]=list(np.linspace(lo,hi,5)) if hi>=lo else []
  for a,u in t.groupby('arm'):
   for task in ['G_loaded','T_s','G_full','min_loaded','min_full']:
    service=task.startswith('min')
    for target in (cfg['G'][str(b)] if task=='min_loaded' else targets[str(b)] if service else cfg['epsilon']):
     if service:w=u[u[task]>=target].sort_values(['er','r','alpha'])
     else:w=u[u.r<=.8*target].sort_values([task,'r','alpha'],ascending=[False,True,True])
     k=None if w.empty else float(w.alpha.iloc[0])
     rows.append(dict(budget=int(b),arm=a,task=task,target=target,alpha=k,boundary_hit=k in [.1,1.8],status='infeasible' if k is None else 'selected'))
 return dict(rows=rows,points=points(rows),targets=targets,design=sha('config/design.json'),data=sha('results/TUNE.csv'))
def evaluate(lock):
 rows=[];out=[]
 for x in lock['rows']:
  if x['alpha'] is None or x.get('passed')==False:
   rows.append(x);continue
  q=s[(s.arm==x['arm'])&(s.budget==x['budget'])&(s.alpha==x['alpha'])]
  assert len(q)==4
  task=x['task'];target=x['target']
  if task.startswith('min'):
   q=q[q['mode']=='EDF'];ok=q[task.replace('min','G')]>=target
  else:ok=(q.R<=target)&(q.R_upper<=target)&~q.R_uncertain
  passed=bool(ok.all())
  rows.append(dict(x,passed=passed))
  for i,row in q.iterrows():
   a=dict(x,**{k:v for k,v in row.items() if k not in x},cell_pass=bool(ok[i]),all_pass=passed)
   if task.startswith('min'):a['G_deviation']=row[task.replace('min','G')]-target
   else:a.update(risk_exceeds=row.R>target,upper_exceeds=row.R_upper>target)
   out.append(a)
 save(stage+'_targets',out)
 return dict(rows=rows,points=points(rows),data=sha('results/'+stage+'.csv'))
def formal():
 tests=[];pairs=[]
 for (b,task,target),t in pd.DataFrame(lock['rows']).groupby(['budget','task','target']):
  ok=t[t.passed==True].set_index('arm').alpha.to_dict()
  for panel in ['R16','M8']:
   primary=task=='G_loaded' and target==1.5
   p=1.;delta=np.nan
   if 'F' in ok:
    for mode in (['EDF'] if task.startswith('min') else ['EDF','OPEN']):
     z=x[(x.budget==b)&(x.panel==panel)&(x['mode']==mode)]
     def get(a):return calc(z[(z.arm==a)&(z.alpha==ok[a])])
     f=get('F')
     for a in ok:
      if a=='F':continue
      y=get(a)
      for metric in ['R','T_s','G_loaded','G_full']:
       if metric not in f:continue
       d=f[metric]-y[metric];r=interval(d)
       pairs.append(dict(split=stage,budget=b,task=task,target=target,panel=panel,mode=mode,baseline=a,F_alpha=ok['F'],other_alpha=ok[a],metric=metric,F=f[metric][0],other=y[metric][0],F_R=f['R'][0],other_R=y['R'][0],F_upper=interval(f['R'])['upper'],other_upper=interval(y['R'])['upper'],relative_pct=d[0]*100/y[metric][0] if y[metric][0] else None,delta_ms=d[0]*1000 if metric=='T_s' else None,**r))
       if primary and mode=='EDF' and a=='CQR' and metric==task:
        delta=d[0]
        if not r['uncertain']:p=(1+np.sum(abs(d[1:]-delta)>=abs(delta)))/len(d)
   if primary:tests.append(dict(panel=panel,budget=b,p=p,delta=delta))
 assert len(tests)==4
 h=0
 for j,r in enumerate(sorted(tests,key=lambda i:i['p'])):
  h=max(h,min(1.,r['p']*(4-j)));r['holm']=h
 save('significance_tests',tests);save('formal_pairs',pairs)
if stage=='TUNE':
 o=summary(load('open'));save('sim_open_frontier',o)
 e=summary(load('edf'));save('sim_edf_frontier',e)
 save('sim_fullbuffer_frontier',e[[c for c in e if not c.startswith('G_loaded')]])
 s=pd.concat([o,e],ignore_index=True);save(stage,s)
 z=choose();save('infeasible_points',[r for r in z['rows'] if r['alpha'] is None] or pd.DataFrame(columns=z['rows'][0].keys()))
 write('config/choices_lock.json',z,True)
else:
 parent='config/'+('choices' if stage=='CHECK' else 'check')+'_lock.json'
 lock=read(parent)
 assert lock['data']==sha('results/'+('TUNE' if stage=='CHECK' else 'CHECK')+'.csv')
 x=load(stage)
 for b,arms in lock['points'].items():
  for a,vals in arms.items():
   q=x[(x.budget==int(b))&(x.arm==a)]
   assert set(q.alpha)==set(vals) and len(q)==4*len(vals)*cfg['seeds'][stage][1]
 s=pd.concat([summary(u) for _,u in x.groupby('mode')],ignore_index=True);save(stage,s)
 z=evaluate(lock);z['parent']=sha(parent)
 write('config/'+stage.lower()+'_lock.json',z,True)
 if stage=='TEST':formal()
