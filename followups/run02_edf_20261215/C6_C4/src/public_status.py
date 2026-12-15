"""Reconcile direct public release evidence with the original signed asset inventory."""
from transfer_watch import *
check=B/'audit/public/public_check.json'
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
 s=snapshot(True)
 save(dict(s,public_downloads_verified=True,public_evidence=str(check)))
 src=B/'src'
 assert sha(src/'clocks.py')==read(B/'results/prelock.json')['files']['src/clocks.py']
 old=(src/'clocks.py').read_text()
 new=old.replace("assert transfer_watch.snapshot()['done']","from public_status import confirmed\n assert confirmed()")
 assert new!=old and new==(src/'verified_clocks.py').read_text()
 files=[check,src/'public_audit.py',src/'public_status.py',src/'verified_clocks.py',src/'clocks.py']
 conf=dict(note='Only the idle prerequisite uses independent public download and tag verification after HTTP 403 in the old anonymous API check. Both original locks must be released. Measurement code is unchanged.',files={str(f.relative_to(B)):sha(f) for f in files})
 out=B/'results/benchmark/public_verification.json'
 if out.exists():assert read(out)==conf
 else:out.write_text(json.dumps(conf,indent=2))
 print('old transfer idle, direct public checks matched')
