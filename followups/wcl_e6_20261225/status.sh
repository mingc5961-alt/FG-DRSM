#!/bin/bash
set -eu
cd /data/E6_reuse_cpu
if flock -n run.lock true; then echo 'Controller inactive'; else
  echo 'Controller locked'
  if test -s logs/pid; then ps -p "$(cat logs/pid)" -o pid,etime,comm || true; fi
fi
tail -8 logs/status
source env.sh
"$PY" -B - <<'PY'
from pathlib import Path
from datetime import datetime
import re, json
root=Path('.')
print(datetime.now().astimezone().isoformat(timespec='seconds'))
if Path('design.lock.sha256').is_file():print('design',Path('design.lock.sha256').read_text().split()[0][:16])
if Path('config/dev.lock.json').is_file():print('Development validation complete: 232 tasks')
for phase,n in [('fixed',384),('TUNE',128),('CHECK',128),('TEST',384)]:
    folder=Path('cache')/phase
    if folder.is_dir():
        op=list(folder.glob('*-OPEN.json'));ed=list(folder.glob('*-EDF-*.json'))
        complete=sum((folder/('R16-'+x.name[3:])).is_file() for x in op if x.name.startswith('M8-'))
        print(f'{phase}: OPEN receipts {len(op)}/{n} ({len(op)*100/n:.1f}%), paired mothers {complete}/{n//2}, local EDF receipts {len(ed)}')
if Path('config/choices.lock.json').exists():
    choices=json.loads(Path('config/choices.lock.json').read_bytes())['choices']
    print('Six caps locked. Feasible choices',sum(x['alpha'] is not None for x in choices.values()),'of',len(choices))
for k in ['check','primary','scan']:
    p=Path('config')/(k+'.lock.json')
    if p.is_file():
        q=json.loads(p.read_bytes())['eligibility']
        print(k,'qualified',sum(r['status']=='qualified' for r in q.values()),'of',len(q))
print('Final verification:', 'available' if Path('archive/verification.json').is_file() else 'pending')
PY
df -h /data | tail -1
