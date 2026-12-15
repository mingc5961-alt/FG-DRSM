"""Read-only fixed-observation comparison for the dev seeds. No selection."""
from supplement_report import *
def go():
 prior=Path(os.environ['PRIOR']);old=prior/'results';acc=v.read(old/'accepted.json')
 assert v.sha(old/'accepted.json')==v.read(AUD/'links.json')['source']
 assert v.sha(old/'jobs.csv')==acc['report_hashes']['results/jobs.csv']
 measured={};by=[]
 for arm,d in [('C6',old),('C7',RES)]:
  planfile=prior/'WCL_C6_C4_EDF_v1/plan/dev_fixed.csv' if arm=='C6' else v.PLAN/'plan/dev_fixed.csv'
  assert v.sha(planfile)==v.read(d/'prelock.json')['files'][str(planfile.relative_to(d.parent))]
  priors={x['task_id']:x for x in v.rows(old/'jobs.csv')}
  for x in v.rows(planfile):
   if x['arm']!=arm or x['split']!='TUNE':continue
   seed=int(x['seed']);g=x['panel'];k=x['task_id']
   f=d/'tasks/TUNE'/x['cell']/(k+'.json')
   ev=f.with_suffix('.zst');c=v.read(f)
   if arm=='C6':assert v.sha(f)==priors[k]['receipt_sha']
   assert c.pop('checksum')==v.digest(c) and v.sha(ev)==c['event_sha']
   j=c['job'];s=c['summary']
   assert v.digest(j)==c['signature'] and j['version']==v.sha(d/'prelock.json') and j['world']==worlds[v.worldfile(g,seed).name]['sha']
   assert j['arm']==arm and j['mode']=='OPEN' and j['split']=='TUNE' and j['panel']==g and j['seed']==seed
   events=v.json.loads(zstandard.ZstdDecompressor().decompress(ev.read_bytes()))
   assert s['prefix_hash']==v.digest([t['input_sha'] for t in events]) and s['uid_hash']==v.digest([t['uid'] for t in events])
   life=np.array([e['L'] for e in events if 'L' in e])
   assert len(life)==803 and len(events)==849 and len(c['scores'])==9
   measured[arm,g,seed]=(s['prefix_hash'],s['uid_hash'],s['centers'],life.mean(),c['scores'])
 assert len(measured)==256
 w=weights(64);summary=[]
 for g in ('R16','M8'):
  arrays=[]
  for seed in design['seeds']['TUNE']:
   a,b=[measured[arm,g,seed] for arm in ('C6','C7')]
   assert a[:2]==b[:2] and a[2]!=b[2]
   item=dict(panel=g,seed=seed,prefix=a[0],uids=a[1],C6_lifetime_s=a[3],C7_lifetime_s=b[3])
   arrays.append([a[3],b[3]])
   for x,y,scale in zip(a[4],b[4],design['grid'],strict=True):
    assert x['scale']==y['scale']==scale
    by.append(dict(**item,scale=scale,C6_T_s=x['effective']/803,C7_T_s=y['effective']/803,C6_risk_pct=100*x['events']/803,C7_risk_pct=100*y['events']/803))
  def report(k,scale,a,b):
   diff=b-a;theta=diff.mean();lo,hi=np.quantile((w@diff)/64-theta,[.025,.975])
   summary.append(dict(panel=g,split='TUNE_OPEN',n=64,scale=scale,metric=k,C6=a.mean(),C7=b.mean(),C7_minus_C6=theta,lo95=theta-hi,hi95=theta-lo))
  report('lifetime_s','independent',*np.array(arrays).T)
  for scale in design['grid']:
   for k in ('T_s','risk_pct'):
    report('risk_pp' if k=='risk_pct' else k,scale,*[np.array([r[arm+'_'+k] for r in by if r['scale']==scale and r['panel']==g]) for arm in ('C6','C7')])
 v.table(AUD/'open_diagnostic_by_seed.csv',by)
 v.table(AUD/'open_diagnostic.csv',summary)
 print('TUNE OPEN prefixes and lifetimes matched on 128 worlds',summary[0],summary[19])
if __name__=='__main__':go()
