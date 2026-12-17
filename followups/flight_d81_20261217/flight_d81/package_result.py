from pathlib import Path
import os,hashlib,zipfile,json,shutil,sys,csv,tempfile,subprocess
H=Path(os.environ['H']);B=Path(os.environ['B']);N=Path(os.environ['NEW']);V=Path(os.environ['V6'])
F=Path(__file__).resolve().parent
D=Path('/mnt/data');D.mkdir(exist_ok=True,parents=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def names(base,items):return [base/f for f in items.split()]
m={'B5':{'n_historical_tasks':900,'event_sha256_match':900,'flight_result_match':900,'daily_numeric_max_abs_error':0.0,'old_absolute_stat_rows':216,'old_contrast_rows':180,'max_absolute_stat_error':0.0,'n_new_jobs_per_model':398,'opportunities_per_model':21736,'windows_per_model':20855,'bootstrap_draws':10000,'seed':20261213},
   'v6':{'n_flight_bank_combinations':778,'eligible_per_model':13440,'n_center_regression':1575,'n_nominal_regression':875,'n_new_center':450,'n_new_nominal':250,'bootstrap_draws':4000,'seed':12072026},
   'software':{'Python':'3.12.13','neural':'CPU FP32, AVX2, run03 C4-81 / C7-81','B5':'per observation','v6':'native v6 batch scoring'},
   'reference_hashes':{}}
for p in names(B,'report.py cells.csv exploratory.csv per_day.csv per_flights.jsonl.gz SHA256SUMS dispatched.json code/heads.py code/simulation.py code/flight.py')+names(N,'test_lock.json src/scoring.py src/analyze.py src/run03_service.py src/study_config.py')+names(V,'fixed_replay.py real_link.py e1_tables.py aggregate_results.py deep_replay.py tables_csv/center.csv tables_csv/open_nominal.csv')+names(Path(os.environ['OUT']),'final_lock.json')+sum([names(N/'models'/arm,'inner.json training.json model.safetensors') for arm in ['C4-81','C7-81']],[]):
    m['reference_hashes'][str(p.relative_to(H))]=sha(p)
(F/'manifest.json').write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
files=names(F,'README.md manifest.json Flight_comparison.xlsx env.sh rerun.sh d81_flights.py baseline.py summarize.py bank_effect.py legacy35.py summarize35.py compact.py workbook.py verify.py package_result.py')
assert sha(F/'d81_flights.py')==sha(F/'replay.py')
files+=sorted(p for p in (F/'results').glob('*') if not p.name.startswith('preview') and p.suffix in ('.csv','.gz'))
checks=''.join(sha(p)+'  '+str(p.relative_to(F))+'\n' for p in files)
target=D/'WCL_real_flight_comparison.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as arc:
    for p in files:arc.write(p,'flight_d81/'+str(p.relative_to(F)))
    arc.writestr('flight_d81/SHA256SUMS',checks)
with tempfile.TemporaryDirectory(dir=F) as t:
    with zipfile.ZipFile(target) as arc:
        assert arc.testzip() is None;arc.extractall(t)
    subprocess.run([sys.executable,'-B',str(Path(t)/'flight_d81/verify.py')],check=True)
for p in [F/'Flight_comparison.xlsx']+names(F/'results','cells_B5_merged.csv v6_center_merged.csv v6_open_nominal_merged.csv summary_8.csv'):
    shutil.copyfile(p,D/p.name)
for p in D.iterdir():
    if p.name in ['WCL_real_flight_comparison.zip','Flight_comparison.xlsx','cells_B5_merged.csv','v6_center_merged.csv','v6_open_nominal_merged.csv','summary_8.csv']:p.chmod(0o644)
print(target,target.stat().st_size,sha(target))
