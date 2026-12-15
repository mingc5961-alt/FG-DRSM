"""Stage gates for the prospectively fixed 192-seed post-hoc study."""
from runner import *
import csv,subprocess,shutil
from supplement_report import check_results,deliver
plan=v.PLAN/'plan'
def release(split):
 rows=[x for x in v.rows(plan/'dev_fixed.csv') if x['split']==split]
 assert len(rows)=={'TUNE':256,'CHECK':512}[split]
 for x in rows:
  assert int(x['seed']) in design['seeds'][split] and x['mode'] in (('OPEN',) if split=='TUNE' else ('OPEN','EDF'))
 return rows
def run_gate(op,version,clocks,tiers):
 pool={x['task_id']:x for x in v.rows(plan/'edf_pool.csv')}
 assert len(pool)==2304
 scores=[]
 for j in op:
  # P95 cannot enter OPEN. Bind those precomputed score rows to this development lock.
  for row in receipt(j)['scores']:scores.append(dict(row,version=version))
 assert len(scores)==2304
 jobs=[];seen=set()
 for iteration in range(19):
  source=RES/'tune_scores.csv';out=RES/'gate'
  columns='scale_key scale panel seed mode events issued eligible effective version status'.split()
  v.table(source,[{key:r[key] for key in columns} for r in scores])
  subprocess.run([sys.executable,'-B','tune_gate.py','plan',str(source),'--out',str(out)],check=True,cwd=v.PLAN)
  z=v.read(out/'selection.json');nextrows=v.rows(out/'next_edf.csv')
  assert z['version']==version and z['source_sha256']==v.sha(source) and z['requested']==len(nextrows)
  history=RES/'rounds'/f'{iteration:02d}'
  for file in [source,out/'selection.json',out/'next_edf.csv',out/'tune_audit.csv']:
   target=history/file.name
   if target.exists():assert v.sha(target)==v.sha(file)
   else:v.write(target,file.read_bytes())
  if z['ready']:
   assert not nextrows and z['executed_edf']==len(jobs)==len(seen) and len(jobs)+z['pruned_edf']==2304
   assert all(x in (0,128) for x in Counter((j['arm'],j['factor']) for j in jobs).values())
   assert len(jobs)%128==0 and 2<=len(jobs)//128<=18
   choices={k.split('.')[0]:x['selected'] for k,x in z['choices'].items()}
   assert set(choices)=={'C4','C6'}
   ver=snapshot_file('choice_lock',dict(development=version,k=len(jobs)//128,selection=v.sha(out/'selection.json'),tune_scores=v.sha(source),choices=choices,raw_tasks=len(op),executed=len(jobs),pruned=z['pruned_edf']))
   return jobs,choices,ver
  batch=[]
  for r in nextrows:
   k=r['task_id'];x=pool[k]
   assert k not in seen and x['mode']=='EDF' and x['split']=='TUNE'
   assert r['scale_key']==x['arm']+'.849.32x32' and float(x['factor'])==float(r['scale']) and r['panel']==x['panel'] and r['seed']==x['seed']
   seen.add(k);batch.append(job(x,version,clocks))
  assert batch and all(n==128 for n in Counter((j['arm'],j['factor']) for j in batch).values())
  dispatch('TUNE_EDF_'+str(iteration+1),batch,tiers)
  jobs.extend(batch)
  scores.extend(receipt(j)['scores'][0] for j in batch)
 raise RuntimeError('gate failed to terminate')
def main():
 version=prelock();tiers=choose()
 op=[job(x,version) for x in release('TUNE')]
 dispatch('TUNE_OPEN',op,tiers)
 if sys.argv[1]=='open':
  progress('WAIT_UPLOAD',done=256,workers=0)
  return
 assert sys.argv[1]=='finish'
 timing=v.rows(RES/'latency.csv')
 assert len(timing)==2 and all(int(x['n'])==15282 for x in timing)
 clocks={x['arm']:float(x['P95_ms'])/1000 for x in timing}
 assert set(clocks)=={'C4','C6'} and min(clocks.values())>0
 dev=snapshot_file('development_lock',dict(prelock=version,timing=v.sign([RES/'latency.csv',*(RES/'benchmark').glob('*')]),
   open_receipts=v.digest([receipt(j)['checksum'] for j in op]),clocks=clocks))
 tune,choices,ver=run_gate(op,dev,clocks,tiers)
 scales={arm:x['scale'] for arm,x in choices.items()}
 checks=[job(x,ver,clocks,scales) for x in release('CHECK')]
 dispatch('CHECK',checks,tiers)
 check_ok=check_results(checks)
 final=snapshot_file('test_lock',dict(check_ok=check_ok,tune_ok={a:c['tune_ok'] for a,c in choices.items()},choices=ver,
  check_scores=v.sha(RES/'check.csv'),check_groups=v.sha(RES/'check_groups.csv'),test_n=192,test_spec=v.sha(plan/'test_192.csv'),
  references=v.sha(AUD/'references.csv'),clocks=clocks,scales=scales,bootstrap=20261213,replicates=10000))
 jobs=[]
 spec={x['cell']:x for x in v.rows(plan/'test_192.csv')}
 assert len(spec)==4
 for batch,seeds in [('first48',design['seeds']['TEST'][:48]),('remaining144',design['seeds']['TEST'][48:])]:
  tasks=[]
  for x in v.rows(plan/'test_jobs.csv'):
   if x['batch']!=batch:continue
   c=spec[x['cell']]
   assert int(x['seed']) in seeds and x['split']=='TEST' and x['mode']=='EDF'
   assert all(c[k]==x[k] for k in ('arm','mode','panel','split')) and c['bank']=='NO_RETRIEVAL' and c['budget']=='849' and c['clock']=='NEW_P95'
   tasks.append(job(x,final,clocks,scales))
  assert len(tasks)==len(seeds)*4
  dispatch('TEST_'+batch,tasks,tiers)
  jobs+=tasks
 all_jobs=op+tune+checks+jobs
 assert len({j['task_id'] for j in all_jobs})==len(all_jobs)==1536+len(tune)
 progress('AUDIT',total=len(all_jobs),done=len(all_jobs),workers=0)
 deliver(all_jobs)
 progress('COMPLETE',total=len(all_jobs),done=len(all_jobs),workers=0)
if __name__=='__main__':main()
