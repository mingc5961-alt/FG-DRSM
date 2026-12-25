"""Planning arithmetic only. Outputs do not constitute a lock or a qualifying comparison."""
from pathlib import Path
from collections import Counter
from statistics import median
import csv, fcntl, io, json, hashlib
base=Path('/data/E6_reuse_cpu')
p=base/'planning'
assert Path.cwd()==base and __debug__
lock=(base/'run.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def read(f):return json.loads(f.read_bytes())
def write(name,data):
    t=p/(name+'.part');t.write_text(data);t.replace(p/name)
def table(name,rows):
    buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    write(name,buf.getvalue())
d=read(p/'audit.json')
m=[]
for f in sorted((p/'dev').glob('*.json')):
    x=read(f); r=x['row']
    assert hashlib.sha256(json.dumps(r,separators=(',',':'),sort_keys=True,allow_nan=False).encode()).hexdigest()==x['digest']
    assert r['split']=='FIT' and r['windows']==803
    m.append(r)
assert len(m)==8 and {(r['seed'],r['panel'],r['mode']) for r in m}=={(s,panel,mode) for s in [9623000,9623001] for panel in ['R16','M8'] for mode in ['OPEN','EDF']}
c=Counter()
for r in m:c.update(r['diagnostics'])
assert c['route']+c['no_route']==3212
profile={mode:{a:median(r['profile_s'][a] for r in m if r['mode']==mode) for a in (['F','plain','SEL','NOE','Q'] if mode=='OPEN' else ['F','plain'])} for mode in ['OPEN','EDF']}
profile.update(diagnostics=dict(c),peak_mib=max(r['rss_mib'] for r in m))
write('dev_summary.json',json.dumps(profile,indent=2)+'\n')
print(json.dumps(profile,indent=2))
# Number of arm × alpha × panel × seed EDF trajectories. OPEN is shared by panel × seed.
# Historical flags mean potential reuse only. Costs are assumptions calibrated against old F.
out=[]
for tag,tune,check,test,cores,edf_sec,open_sec,factor,misc in [
    ('fast',6*6*128,6*4*128,7*4*384,20,6.5,20,1.15,.35),
    ('base',6*8*128,6*5*128,7*5*384,16,7.5,25,1.20,.50),
    ('heavy',6*12*128,6*6*128,7*6*384,16,9,35,1.25,.75),
    ('full_grid_no_reuse',7*35*128,7*6*128,7*6*384,12,9,35,1.25,.75)]:
    edf=tune+check+test
    op=(192+64+64+192)*2
    seconds=(edf*edf_sec+op*open_sec)
    out.append(dict(scenario=tag,workers=cores,tune_edf=tune,check_edf=check,test_edf=test,total_edf=edf,
      shared_open=op,sec_per_edf=edf_sec,sec_per_shared_open=open_sec,overhead_factor=factor,
      other_hours=misc,worker_hours=round(seconds/3600,2),elapsed_h=round(seconds*factor/cores/3600+misc,2)))
table('cpu_budget.csv',out)
grid=[]
for t in [1.5,.5,1.,2.,3.,5.]:
    for a in ['F','SEL','NOE','SHUF','MIN','WQ','DISP']:
        grid.append(dict(arm=a,cap_pct=t,tune_max_pct=round(.8*t,2),q='per_arm_4groups' if a in ['F','SEL','NOE','SHUF'] else 'NA',
          tune_pairs=64,check_pairs=64,test_pairs_if_eligible=192,grid_n=35,qualification_cells=4,
          confirmatory_contrasts=2 if t==1.5 and a in ['SEL','SHUF','WQ'] else 0,status='planned_only'))
assert len(grid)==42 and sum(x['confirmatory_contrasts'] for x in grid)==6
table('matrix.csv',grid)
