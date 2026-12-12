"""Repair only the descriptive pairing export. Keep all original receipts and primary tests."""
from pathlib import Path
import os,sys
D=Path(__file__).resolve().parents[1];os.chdir(D)
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(D))
import reporting
import pandas as pd,numpy as np
src=(D/'reporting.py').read_text()
assert src.count('r.shift,')==2
source='def export(data):\n    summary=[];diffs=[];daily=[];cache={}\n'+src[src.index('    def effects'):src.index("    primary_results=pd.read_csv")]
source=source.replace('r.shift,',"r['shift'],")
env=dict(vars(reporting));exec(source,env)
tasks=pd.read_csv('tasks.csv',dtype=str,keep_default_na=False)
frames=[]
for k in ('world','day'):
    a=pd.read_csv(f'per_{k}.csv.gz',low_memory=False,dtype={'cluster_key':str})
    frames.append(a[['task_id','events','issued','effective','eligible','mbps','delay_s','day']])
data=tasks.merge(pd.concat(frames),on='task_id',validate='one_to_one')
assert len(data)==56222
env['export'](data)
z=pd.read_csv('all_cells.csv')
assert z.cell_id.nunique()==1140
for k in ('horizon_paired','closed_loop_paired','daily_differences','latency_and_rf','transfer_and_subgroups'):
    df=pd.read_csv(k+'.csv');print(k,len(df));assert not df.empty
print('All exports complete')
