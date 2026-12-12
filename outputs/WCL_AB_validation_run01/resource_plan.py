import csv,json,shutil,os
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
def size():
    timings={r['budget']:r for r in csv.DictReader(open(D/'timing.csv'))}
    cells=list(csv.DictReader(open(D/'plan/matrix.csv',encoding='utf-8-sig')))
    rows=[]
    for r in cells:
        b=r['budget'];n=int(r['n_units'])
        if b in timings:
            t=timings[b]
            rows.append(dict(cell_id=r['cell_id'],block=r['block'],budget=b,n=n,
                estimated_reference_cpu_h=n*float(t['cpu_s'])/3600,estimated_reference_bytes=n*int(t['compressed_bytes'])))
    with open(D/'resource_estimate.csv','w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    hours=sum(r['estimated_reference_cpu_h'] for r in rows)
    free=shutil.disk_usage(D).free
    data=dict(reference='F R16 9613000 EDF zero, cached physical world, excludes real replay, tuning and hardware contention',
              simulation_cpu_h=hours,ideal_hours_8=hours/8,ideal_hours_32=hours/32,
              compressed_bytes=sum(r['estimated_reference_bytes'] for r in rows),free_bytes=free,
              physical_cache_704_worlds=704*(D/'world_cache/physical-v1-9613000-R16.npz').stat().st_size,
              max_worker_KiB=max(int(v['rss_kib']) for v in timings.values()))
    (D/'resources.json').write_text(json.dumps(data,indent=2))
if __name__=='__main__':size()
