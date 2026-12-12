"""Only reads progress counters and unblinded development timings."""
from pathlib import Path
from collections import Counter
import json,csv,datetime,os
d=Path(__file__).resolve().parent
def report():
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    measurements=sorted(f.stem for f in (d/'latency').glob('*.npz'))
    stages=[('fit',64),('tune',2048),('calcheck',2688)]
    counts={phase:len(list((d/phase).glob('*.npz' if phase=='fit' else '*/*.json'))) for phase,n in stages}
    counts['latency']=len(measurements)
    if not (d/'freeze.json').exists():
        phase='benchmark' if len(measurements)<9 else 'probes' if not (d/'development_probes.csv').exists() else 'tune' if not (d/'calibration_lock.json').exists() else 'calcheck'
        meta=dict(total=56222,completed=0,phase=phase,updated_utc=now,development=counts,measured=measurements,test_open=False)
        (d/'run_manifest.json').write_text(json.dumps(meta,indent=2))
        with open(d/'plan/matrix.csv',encoding='utf-8-sig') as src,open(d/'cell_status.csv','w') as dest:
            rows=csv.DictReader(src);w=csv.DictWriter(dest,fieldnames=rows.fieldnames+['done','status'])
            w.writeheader()
            for r in rows:w.writerow(dict(r,done=0,status='待运行'))
    print((d/'run_manifest.json').read_text())
if __name__=='__main__':report()
