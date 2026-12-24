from e5base import *
import zipfile
from datetime import datetime
root=Path.cwd()
for k in ['choices','check','test']:
 a=read('config/'+k+'_lock.json')
 assert a['data']==sha('results/'+{'choices':'TUNE','check':'CHECK','test':'TEST'}[k]+'.csv')
for k,h in read('config/input_manifest.json').items():
 if h:assert sha(k)==h,k
for n in range(1,7):
 for ext in ['pdf','svg','png']:assert Path(f'figures/E5-{n}.{ext}').stat().st_size>500
for k in ['summary','significance_tests','paired_contrasts','equal_risk_deadline','equal_risk_throughput','equal_throughput_risk','deployment_shift','pareto_dominance','bootstrap_intervals','regression_check']:
 assert Path('results/'+k+'.csv').stat().st_size>50
audit={}
for stage in ['reg','flight','open','edf','CHECK','TEST']:
 files=list(Path('cache/'+stage).glob('*.json'));audit[stage]=sum(len(receipt(p)) for p in files)
assert audit['edf']==audit['open']==44800 and audit['flight']==48755
start=datetime.fromisoformat(Path('logs/status').read_text().split()[0])
write('results/audit.json',dict(counts=audit,wall_s=time.time()-start.timestamp(),training=False,flight_cache='125/125 + 398/398',e4='unavailable'))
files=sorted(p for p in Path('.').rglob('*') if p.is_file() and p.parts[0] not in ('cache','logs') and p.suffix not in ['.tmp','.zip','.pyc'] and p.name!='SHA256SUMS')
files+=[p for p in Path('logs').glob('*.log') if p.name!='pack.log']
Path('SHA256SUMS').write_text(''.join(f'{sha(p)}  {p}\n' for p in files))
for kind in ('full','review'):
 path=root/(root.name+'_'+kind+'.zip')
 tmp=path.with_suffix('.tmp')
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
  selected=[p for p in files if kind=='full' or p.parts[0] not in ('logs','code')]
  for p in selected:z.write(p)
  z.writestr('SHA256SUMS',''.join(f'{sha(p)}  {p}\n' for p in selected))
 with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
 tmp.replace(path);print(path,sha(path))
print(read('results/audit.json'))
print(Path('REPORT_CN.md').read_text())
