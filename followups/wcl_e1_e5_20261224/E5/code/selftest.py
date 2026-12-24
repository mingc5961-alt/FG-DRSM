"""In-memory synthetic fixtures to exercise control flow. Never write experimental data."""
from metrics5 import *
import tempfile,sys,shutil
root=Path.cwd()
with tempfile.TemporaryDirectory(dir='cache') as temp:
 os.chdir(temp)
 for d in ['results','figures','config']:Path(d).mkdir()
 shutil.copy(root/'config/design.json','config')
 shutil.copy(root/'config/input_manifest.json','config')
 def mock(stage):
  rows=[]
  for b in [849,433]:
   for a in cfg['arms']:
    for g in ['R16','M8']:
     for mode in ['OPEN','EDF']:
      for k in (grid if stage in ['open','edf'] else read('config/'+('choices' if stage=='CHECK' else 'check')+'_lock.json')['points'][str(b)][a]):
       if stage=='open' and mode!='OPEN' or stage=='edf' and mode!='EDF':continue
       for i in range(5):
        rows.append(dict(budget=b,panel=g,arm=a,mode=mode,alpha=k,split='TUNE' if stage in ('open','edf') else stage,N=1000,events=int(k*7)+i,T=500*k,delay_ms=1,duration=180,loaded=180e6*(400*k+i),full=180e6*(500*k+i),seed=i))
  return pd.DataFrame(rows)
 for k in cfg['seeds']:cfg['seeds'][k][1]=5
 for k in ['TUNE','CHECK','TEST']:
  sys.argv=['analysis',k];env={'mock':mock}
  exec((root/'code/analysis5.py').read_text().replace('stage=sys.argv[1]','stage=sys.argv[1];load=mock'),env)
  print('PASS',k)
 for p in (root/'results').glob('flight*.csv'):shutil.copy(p,'results')
 shutil.copy(root/'results/regression_check.csv','results')
 import report
 report.flightboot=lambda:None
 report.report();print('PASS reporting')
 os.chdir(root)
