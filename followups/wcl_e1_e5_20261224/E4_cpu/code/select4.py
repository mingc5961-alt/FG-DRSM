from metrics5 import *
import sys
stage,arm=sys.argv[1:]
base=Path(os.environ['E5'])
budgets=[b for b in cfg['budgets'] if arm.endswith('-81') or b not in (849,433)]
def file(k):return f'config/{arm}-{k}.json'
def data(k):
 start,n=cfg['seeds']['TUNE' if k in ['open','edf'] else k]
 plan=read(file(k)) if k!='open' else {str(b):grid for b in budgets}
 rows=[z for p in sorted(Path(f'cache/{arm}/{k}').glob('*.json')) for z in receipt(p)]
 modes=['OPEN'] if k=='open' else ['EDF'] if k=='edf' else ['OPEN','EDF']
 if not rows:
  assert not any(plan.values())
  return pd.DataFrame(columns=keys+['R','G_loaded'])
 x=pd.DataFrame(rows)
 assert not x.duplicated(keys+['seed']).any() and set(x.arm)=={arm}
 assert set(x.seed)==set(range(start,start+n)) and x.groupby(keys).size().eq(n).all()
 assert len(x)==sum(map(len,plan.values()))*2*n*len(modes)
 s=summary(x,boot=k in ['CHECK','TEST'])
 for b in budgets:
  for g in ['R16','M8']:
   for m in modes:
    assert set(s[(s.budget==b)&(s.panel==g)&(s['mode']==m)].alpha)==set(plan[str(b)])
 save(arm+'-'+k,s)
 return s
def ledger(rows,name):
 write(file(name),rows,True)
def plan(rows,name):
 ledger({str(b):sorted({r['alpha'] for r in rows if r['budget']==b and r['status'] in ('selected','passed')}|({cfg['fixed'][arm]} if name=='TEST' else set())) for b in budgets},name)
def cells(s,b,k):
 return s[(s.budget==b)&(s.alpha==k)]
if stage=='open':
 s=data('open')
 ledger({str(b):[k for k in grid if cells(s,b,k).R.max()<=max(cfg['targets'])*cfg['margin']] for b in budgets},'edf')
elif stage=='edf':
 s=data('edf');o=pd.read_csv(f'results/{arm}-open.csv')
 rows=[]
 for b in budgets:
  for target in cfg['targets']:
   choices=[]
   for k in read(file('edf'))[str(b)]:
    q=cells(s,b,k);p=cells(o,b,k)
    assert len(q)==len(p)==2
    r=max(q.R.max(),p.R.max())
    if r<=target*cfg['margin']:choices.append((-q.G_loaded.mean(),r,k))
   a=min(choices)[2] if choices else None
   rows.append(dict(arm=arm,budget=b,target=target,alpha=a,status='selected' if a else 'infeasible'))
 ledger(rows,'choices');plan(rows,'CHECK')
elif stage=='CHECK':
 s=data('CHECK');rows=read(file('choices'))
 for r in rows:
  if r['alpha'] is None:continue
  q=cells(s,r['budget'],r['alpha']);assert len(q)==4
  r['status']='passed' if ((q.R<=r['target'])&(q.R_upper<=r['target'])&~q.R_uncertain).all() else 'CHECK_failed'
 ledger(rows,'checked');plan(rows,'TEST')
elif stage=='TEST':
 s=data('TEST');rows=read(file('checked'))
 if not arm.endswith('-81'):
  old=read(base/'config/check_lock.json')['rows']
  for r in old:
   if r['arm']==arm and r['task']=='G_loaded' and r['target'] in cfg['targets']:
    rows.append(dict(arm=arm,budget=r['budget'],target=r['target'],alpha=r['alpha'],status='infeasible' if r['alpha'] is None else 'passed' if r['passed'] else 'CHECK_failed'))
  prev=pd.read_csv(base/'results/TEST.csv',float_precision='round_trip')
  s=pd.concat([s,prev[prev.arm==arm]],ignore_index=True)
 assert len(rows)==18
 rows.extend(dict(arm=arm,budget=b,target=0,alpha=cfg['fixed'][arm],status='frozen') for b in cfg['budgets'])
 out=[]
 for r in rows:
  b=r['budget'];target=r['target'] or 1.5
  meta=dict(r,source='E5' if b not in budgets else 'new',boundary_hit=r['alpha'] in [.1,1.8])
  if r['status'] not in ('passed','frozen'):
   out.extend(dict(meta,panel=g,mode=m,qualified=False) for g in ['R16','M8'] for m in ['OPEN','EDF'])
   continue
  q=cells(s,b,r['alpha']);assert len(q)==4
  ok=(q.R<=target)&(q.R_upper<=target)&~q.R_uncertain
  for i,x in q.iterrows():
   out.append(dict(x.to_dict(),**meta,qualified=bool(ok.all()),cell_pass=bool(ok[i])))
 assert len(out)==108
 save(arm+'-budget',out)
 ledger(dict(result=sha(f'results/{arm}-budget.csv'),parent=sha(file('checked'))),'done')
