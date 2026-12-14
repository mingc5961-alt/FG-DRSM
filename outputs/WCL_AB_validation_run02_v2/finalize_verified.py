from pathlib import Path
import runpy,sys,json,hashlib
d=Path(__file__).parent.resolve()
if '--validate' in sys.argv:runpy.run_path(str(d/'analyze.py'))['validate']()
assert json.loads((d/'accepted.json').read_text())['total']==50564
runpy.run_path(str(d/'report_fix.py'))['report']()
(d/'report_revision.json').write_text(json.dumps({x:hashlib.sha256((d/x).read_bytes()).hexdigest() for x in ('report.py','report_fix.py','finalize_verified.py','accepted.json','evaluation.csv','eligibility.csv','tree_effects.csv','inference/joint.csv')},indent=2))
