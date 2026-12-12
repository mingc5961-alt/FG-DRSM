from binding import *
import csv,re,datetime
info=json.loads((D/'provenance.json').read_bytes())
assert not info['overlap'] and info['head']==HEAD
hits=list(csv.reader(open(D/'possible_collisions.csv')))
for path,k,x in hits:
    assert re.search('[a-f0-9]'+k+'|'+k+'[a-f0-9]',x),x
assert pd.read_csv(D/'historical_anchors.csv').matched.all()
assert 'old_flight 49' in (D/'regression.log').read_text()
assert 'ok=128, bad=0, missing=0' in (D/'restore.log').read_text()
files=['plan/matrix.csv','plan/preregister.json','split_manifest.csv','provenance.json','inference.py','binding.py','development.py','heads.py','sources.py']
record=dict(time_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scope='fit and primary contrasts only',sha256={k:sha(D/k) for k in files},
  ignored_hex_substrings=len(hits),seed_overlap=[],fit_train=[9613000,9613023],fit_calibration=[9613024,9613031],
  q='Use the two normalized within-source distributions times ne*exp(-cost/tau) and nl. ESS<2 falls back to K. Apply duration multiplier once.')
f=D/'fit_lock.json'
if f.exists():assert json.loads(f.read_bytes())['sha256']==record['sha256']
else:f.write_text(json.dumps(record,indent=2))
