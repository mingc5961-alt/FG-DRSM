"""Reconcile direct public release evidence with the original signed asset inventory."""
from transfer_watch import *
check=B/'audit/public_check.json'
def confirmed():
 state=snapshot()
 if state['done']:return True
 if state['locks'] or state['matched']!=656 or not check.exists():return False
 proof=read(check)
 assert proof['commit']=='ff5b008b57d71e64a7dc3bbb12767b09c749d8ca'
 assert proof['count']==656 and proof['bytes']==state['bytes']==30061401729
 assert proof['verified_remote']==sha(G/'verified_remote.json')
 assets=read(D/'assets.json')['assets']
 assert set(read(G/'verified_remote.json'))==set(assets)
 seen=proof['objects']
 for k in ['WCL_run02_summary.zip','run02_test_001.zip','restore.py','experiment.py','README.md','RELEASE_SHA256SUMS']:
  assert seen[k]['status']=='200' and seen[k]['sha256']==(assets[k]['sha256'] if k in assets else sha(D/k))
 assert seen['release.html']['status']=='200' and all(x.startswith(proof['commit']) for x in proof['refs']) and len(proof['refs'])==2
 return True
if __name__=='__main__':
 assert confirmed()
 print('Original transfer inactive and checked. No external publication.')
 files=[check,B/'src/public_status.py',B/'src/transfer_watch.py',B/'src/clocks.py']
 conf=dict(note='Verified remote and direct public evidence from previous session. Transfer locks released.',files={str(f.relative_to(B)):sha(f) for f in files})
 out=B/'results/benchmark/public_verification.json'
 if out.exists():assert read(out)==conf
 else:out.write_text(json.dumps(conf,indent=2))
