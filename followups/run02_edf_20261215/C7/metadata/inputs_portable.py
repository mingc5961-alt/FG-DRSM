"""Verify reusable data and the signed reference receipts without modifying either source."""
from pathlib import Path
import os,sys,hashlib,collections,json
import v2_common as v
a=v.R/'audit';prior=Path(os.environ['PRIOR']);r=prior/'results';o=Path(os.environ['O'])
def audit():
 acc=r/'accepted.json'
 assert v.sha(acc)==v.read(prior/'audit/independent_verification.json')['accepted']=='e2a5b17c5bc7b1a795af019d6ffabc731d723fcddc42c819dcbae365c82d7895'
 for f,h in v.read(acc)['report_hashes'].items():assert v.sha(prior/f)==h
 pre=v.read(r/'prelock.json')['files']
 for k in ['audit/anchor.json','audit/baseline.json','audit/worlds.json','audit/v6_sources.json','audit/references.csv']:
  assert v.sha(prior/k)==pre[k]
  if k not in ['audit/anchor.json','audit/references.csv']:assert v.sha(v.R/k)==pre[k]
 for k,h in pre.items():
  if k.startswith('src/main/code/'):assert v.sha(v.R/k)==h
 for k,h in v.read(a/'v6_sources.json').items():assert v.sha(v.ROOT/k)==h
 d=v.read(v.PLAN/'plan/design.json')
 for k,h in d['sha256_source'].items():assert v.sha(v.LOCK/k)==h
 assert d['parent_sha256']==pre['WCL_C6_C4_EDF_v1/plan/design.json']
 worlds=v.read(a/'worlds.json')
 assert len(worlds)==710
 for i,(name,rec) in enumerate(worlds.items()):
  path=v.D/'world_cache'/name
  assert path.is_symlink() and str(path.resolve())==rec['source'] and v.sha(path)==rec['sha'],path
 print('World hashes checked',len(worlds))
 allowed=[o.resolve(),Path(os.environ['WORLD_CACHE_ROOT']).resolve(),prior.resolve(),v.R.resolve()]
 links={str(p.relative_to(v.R)):str(p.resolve(strict=True)) for folder in ['src','models','venv'] for p in (v.R/folder).rglob('*') if p.is_symlink()}
 for k,dest in links.items():
  assert any(Path(dest).is_relative_to(parent) for parent in allowed),(k,dest)
 assert sys.prefix==str(v.R/'venv')
 assert all(not getattr(m,'__file__',None) or not any(str(m.__file__).startswith(str(x)+'/') for x in [o,prior]) for m in list(sys.modules.values()))
 v.save(a/'symlinks.json',links)
 old=v.rows(prior/'audit/references.csv')
 assert len(old)==1920
 oo={x['task_id']:x for x in old}
 refs=v.rows(r/'test_by_seed.csv');assert len(refs)==len(set(x['task_id'] for x in refs))==2688
 lock=v.read(r/'test_lock.json')
 for x in refs:
  k=x['task_id'];arm=x['arm'];seed=int(x['seed']);g=x['panel']
  assert 9624000<=seed<=9624191 and x['mode']=='EDF' and x['clock']=='NEW_P95' and x['budget']=='849'
  assert x['world']==worlds[v.worldfile(g,seed).name]['sha']
  if arm in ('C4','C6'):
   assert x['version']==v.sha(r/'test_lock.json') and abs(float(x['delay_s'])-lock['clocks'][arm])<1e-15 and float(x['scale'])==lock['scales'][arm]
   f=r/'tasks/TEST'/k.split('_')[0]/(k+'.json')
   c=v.read(f);job=c['job']
   assert c.pop('checksum')==v.digest(c) and v.digest(job)==c['signature'] and job['version']==x['version']
   assert job['seconds']==lock['clocks'][arm] and job['world']==x['world'] and job['seed']==seed and job['panel']==g and job['arm']==arm
  else:
   assert all(x[z]==y for z,y in oo[k].items())
   assert x['version']==v.sha(v.OUT/'final_lock.json')
   f=Path(os.environ['OLD'])/'shards'/x['version']/k.split('_')[0]/(k+'.json')
  assert x['receipt_sha']==v.sha(f) and x['event_sha']==v.sha(f.with_suffix('.zst'))
 v.write(a/'references.csv',(r/'test_by_seed.csv').read_bytes())
 assert v.sha(a/'references.csv')==v.read(acc)['report_hashes']['results/test_by_seed.csv']
 print('TEST EDF references matched',len(refs))
 # Preserve original release inventory, only inspect the archives via their member lists.
 import gzip
 files=v.read(v.ROOT/'server-files.json')
 parts=json.loads(gzip.decompress((o/'github_upload/repo/run02/members.json.gz').read_bytes()))
 assert len(parts)==654
 search=[*files]+[x[0] for z in parts.values() for x in z]
 assert not any(k.lower().endswith(('.safetensors','.pth','.pt','.ckpt')) or '.model-cache/' in k for k in search)
 z=v.read(v.M/'model_manifest.json')
 item,=[x for x in z if x['id']=='FG-DSRM/C7' and not x['training']['donors']]
 assert all(x['sha256']!=item['sha256'] for x in files.values()) and all(x[-1]!=item['sha256'] for z in parts.values() for x in z)
 git=a/'github';assets={f.stem:len(f.read_text().splitlines()) for f in git.glob('*.assets')}
 assert sum(assets.values())==1033
 v.save(a/'provenance.json',dict(archive=item,upstream='https://github.com/mingc5961-alt/FG-DRSM',history=v.HEAD,refs=v.sha(git/'refs.txt'),tree=v.sha(git/'all_trees.txt'),assets=assets,run02_member_count=sum(map(len,parts.values())),v6_members=len(files),prior_accepted=v.sha(acc),archive_weights_found=False))
 v.save(a/'links.json',dict(environment=v.sha(a/'packages.txt'),prior=str(prior),symlink_sha=v.sha(a/'symlinks.json'),links=len(links),worlds=710,references=len(refs),source=v.sha(acc),root=str(v.R)))
if __name__=='__main__':audit()
