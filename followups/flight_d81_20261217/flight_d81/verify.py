"""No project imports, no ML dependencies. Run with standard Python after extraction."""
from pathlib import Path
from collections import defaultdict
import math,hashlib,csv,gzip
if not __debug__:raise RuntimeError('Run without -O')
here=Path(__file__).resolve().parent
if (here/'SHA256SUMS').exists():
    for line in (here/'SHA256SUMS').read_text().splitlines():
        digest,path=line.split('  ',1)
        assert hashlib.sha256((here/path).read_bytes()).hexdigest()==digest,path
r=here/'results'
def rows(name):
    with open(r/(name+'.csv'),encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def same(x,y):assert math.isclose(float(x),float(y),rel_tol=1e-11,abs_tol=1e-10),(x,y)
checks=rows('regression_900')
assert len(checks)==900
for a in checks:
    assert a['original_sha']==a['event_sha']
    assert all(a[k]=='1' for k in ['flight_match','count_match','centers_match','prefix_match'])
    assert all(float(a[k])==0. for k in a if k.endswith('_delta'))
assert len(rows('old_stats_regression'))==396
for a in rows('old_stats_regression'):
    assert all(float(a[k])==0 for k in ['estimate','low','high','upper','uncertain'])
assert len(rows('matched_inputs'))==300
assert all(all(a[k]=='1' for k in a if k.startswith('same_')) for a in rows('matched_inputs'))
s=defaultdict(lambda:defaultdict(float))
with gzip.open(r/'B5_windows.csv.gz','rt',newline='') as f:
    for a in csv.DictReader(f):
        c=a['cell'];b=s[c];b['opportunities']+=1
        if not int(a['full_window']):continue
        d=float(a['d']);l=float(a['L']);b['n']+=1
        b['events']+=d>l+1e-8;b['T']+=min(d,l);b['L']+=l;b['d']+=d
        if a['sq_3']:
            for m in ['sq_3','angle_3','hit_3','radial_3']:b[m]+=float(a[m])
        b['ref']=a['geometry_reference']
assert len(s)==80
day=defaultdict(list)
for a in rows('by_day_unique'):day[a['cell']].append(a)
assert len(day)==80
assert len(rows('summary_8'))==96
for a in rows('summary_8'):
    cell=a['cell'];b=s[cell];g=s[b['ref']];n=b['n']
    assert len(day[cell])==int(a['days'])
    for k in ('n','events','opportunities'):same(a[k],b[k])
    def total(k):return math.fsum(float(x[k]) for x in day[cell])
    same(a['link_Mbps'],total('bits')/total('duration')/1e6)
    same(a['rmse_3'],math.sqrt(g['sq_3']/n));same(a['angle_3'],g['angle_3']/n)
    same(a['hit_pct_3'],100*g['hit_3']/n);same(a['radial_3'],g['radial_3']/n)
    same(a['effective_s'],b['T']/n);same(a['risk_pp'],100*b['events']/n)
    same(a['mean_L'],b['L']/n);same(a['mean_d'],b['d']/n)
    same(float(a['effective_s'])+float(a['U']),b['L']/n);same(float(a['effective_s'])+float(a['O']),b['d']/n)
for k in ['cells_B5','v6_center','v6_open_nominal']:
    new=rows(k+'_append')
    assert rows(k+'_merged')[-len(new):]==new
assert len(rows('cells_B5_append'))==24
v6=rows('v6_neural_flight')
for kind,fields in [('center','rmse_1s_m rmse_2s_m rmse_3s_m p90_1s_m p90_2s_m p90_3s_m angle_deg_3s hit_pct_3s geometry_life_s'),('open_nominal','risk_pct effective_s mean_hold_s U_s O_s')]:
    index=defaultdict(lambda:defaultdict(list))
    def key(x):return tuple(x[k] for k in ['scene','bank','method','subgroup'])
    for a in v6:index[key(a)][a['cluster']].append(a)
    for a in rows('v6_'+kind+'_append'):
        m=a['metric'];assert m in fields.split()
        z=index[key(a)];assert int(a['n_clusters'])==len(z)
        daily=[math.fsum(float(t[m]) for t in values)/len(values) for values in z.values()]
        same(a['mean'],math.fsum(daily)/len(daily))
for a in rows('v6_old_check'):
    assert float(a['max_abs_error'])<1e-10 and float(a['T0_max_abs_error'] or 0.)<1e-10
print('Verified archive, 80 unique B5 cells, 96 B5 comparison rows and all new v6 means.')
