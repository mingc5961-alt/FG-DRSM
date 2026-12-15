import v2_common as v
from heads import weights_for
import development,zstandard,sys,os
from pathlib import Path
old=Path(os.environ['OLD'])
audit=v.R/'audit'
v.p.warm()
development.checks()
for k in ('EL','0','L','E'):weights_for(k)
clocks={x['path']:float(x['P95'])/1000 for x in v.rows(v.OUT/'latency.csv')}
choices=v.read(v.OUT/'choices.json')
refs={x['task_id']:x for x in v.rows(v.OUT/'evaluation.csv') if x['task_id'] in ('R0065_9624000','R0066_9624000')}
result=[]
for c in v.rows(v.LOCK/'matrix.csv'):
 if c['cell'] not in ('R0065','R0066'):continue
 k=c['cell']+'_9624000'
 x=refs[k];assert x['version']==v.sha(v.OUT/'final_lock.json')
 r=v.config(c,clocks)
 r['world']=v.world_for('R16',9624000)
 assert v.stress.physical_hash(r['world'])==v.read(audit/'worlds.json')[v.worldfile('R16',9624000).name]['world']
 start=v.time.monotonic()
 a,e,_=v.simulate(c,9624000,r,float(choices[c['scale_key']]['scale']))
 for key in ('events','issued','eligible','prefix_hash','centers'):assert str(a[key])==x[key],key
 for key in ('mbps','effective'):assert abs(float(a[key])-float(x[key]))<1e-6,key
 out=audit/'anchor'/(k+'.zst')
 v.write(out,zstandard.ZstdCompressor(3).compress(v.encode(e)))
 result.append(dict(task=k,mode=c['mode'],event_sha=v.sha(out),summary=a,pss=v.pss(),wall=v.time.monotonic()-start))
 print(k,'matched',a['events'],a['effective'],a['mbps'])
assert len(result)==2
v.save(audit/'anchor.json',dict(hardware=v.read(v.OUT/'timing_lock.json')['config'],ok=True,results=result,old=v.sha(v.OUT/'final_lock.json'),environment=v.sha(audit/'packages.txt')))
