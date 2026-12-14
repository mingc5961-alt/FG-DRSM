from pathlib import Path
import os,hashlib,zipfile,shutil,json,csv
R=Path(os.environ['ROOT']);P=Path(os.environ['OUT']);S=P.parent/'WCL_supplement_10h';D=Path(__file__).resolve().parent;dest=Path('/mnt/data')
def digest(f):
 with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
assert digest(P/'final_lock.json')==json.load(open(P/'accepted.json'))['version']
assert digest(S/'registration.json')=='843792ce3c95cfd1e11d2055a51cfdb178462ce48ebad63d6871d52b03feeb7c'
assert 'audit complete' in (D/'after.log').read_text() and 'tree_effects.csv identical' in (D/'stat_check.log').read_text()
assert '最终快照' in (D/'WCL_run02_progress.txt').read_text()
def count(f):
 with open(f) as fp:return sum(1 for row in csv.DictReader(fp))
for f,n in [(P/'evaluation.csv',30468),(P/'eligibility.csv',38),(P/'tree_effects.csv',120),(P/'inference/joint.csv',12),(S/'logical.csv',66048)]:assert count(f)==n
files={}
def take(prefix,root,patterns):
 for pat in patterns.split():
  matches=[x for x in root.glob(pat) if x.is_file()]
  assert matches,pat
  for x in matches:files[prefix+str(x.relative_to(root))]=x
take('',D,'README.txt WCL_run02_report.* WCL_run02_progress.txt *.png *.csv stat_check.log')
take('',R,'verify_end.txt')
take('primary/',P,'inference/*.csv locked_plan/matrix.csv locked_plan/design.json locked_plan/conditional.json cells.csv exploratory.csv schedule.csv tree_effects.csv sources.csv by_day.csv leave_day.csv power.csv latency.csv final_lock.json tune_lock.json timing_lock.json check_lock.json eligibility.csv accepted.json report_revision.json REPORT.md choices.json fit_resources.json environment.txt inner.json corrected_points.json check_groups.csv run01_shards.json old_raw/changes.csv old_raw/eligibility_diff.csv historic/comparison.json historic/eventcheck.json gate/002/selection.json gate/002/tune_audit.csv')
take('supplement/',S,'summary.csv pairs.csv schedule.csv tree.csv matrix.csv REPORT.md SUPPLEMENT.md registration.json run_lock.json run_complete.json accepted.json')
def archive(name):
 f=D/name;tmp=f.with_suffix('.partial')
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  sums=[]
  for name,x in sorted(files.items()):
   z.write(x,name);sums.append(digest(x)+'  '+name)
  z.writestr('SHA256SUMS','\n'.join(sums)+'\n')
 with zipfile.ZipFile(tmp) as z:
  assert len(z.namelist())==len(files)+1
  for line in z.read('SHA256SUMS').decode().splitlines():
   h,k=line.split('  ',1)
   with z.open(k) as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==h,k
 tmp.replace(f);print(f.name,len(files),f.stat().st_size,digest(f),flush=True)
archive('WCL_run02_summary.zip')
take('primary/',P,'*.py SHA256SUMS *.csv *.json *.jsonl.gz locked_plan/* gate/*/* code/*.py old/*.py historic/*.py historic/*.csv historic/*.json historic/*.log old_raw/*.joblib old_raw/?.json old_raw/*.csv old_raw/*.csv.gz benchmark/*.json benchmark/*.npy reproduce/**/* rechecked/*')
take('supplement/',S,'SHA256SUMS logical.csv *.py launch supervisor supplement.log status.json')
take('',D,'*.py *.sh report_template.md profile.log after.log timings/*')
take('primary/fit/',Path(os.environ['A'])/'fit','trees.joblib')
archive('WCL_run02_reproduction.zip')
keys=['WCL_run02_report.html','WCL_run02_report.md','WCL_run02_progress.txt','WCL_run02_summary.zip','WCL_run02_reproduction.zip','contrasts.png','transfer.png','README.txt']
(D/'SHA256SUMS').write_text(''.join(digest(D/f)+'  '+f+'\n' for f in keys))
for k in keys+['SHA256SUMS']:
 f=D/k;target=dest/('WCL_run02_SHA256SUMS.txt' if k=='SHA256SUMS' else k)
 tmp=target.with_suffix('.part');shutil.copyfile(f,tmp);assert digest(f)==digest(tmp);tmp.replace(target)
