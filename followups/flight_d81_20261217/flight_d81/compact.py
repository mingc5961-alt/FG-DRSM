"""Portable per-window scores with no position vectors or input traces."""
from summarize import *
import gzip,csv
base.init()
def compact():
    old_files=sorted(base.MAN)
    fields=['cell','day','unit','lap','time','full_window','d','raw','L','sq_3','angle_3','hit_3','radial_3','geometry_reference']
    with gzip.open(R/'B5_windows.csv.gz','wt',newline='',compresslevel=5) as f:
        w=csv.writer(f);w.writerow(fields)
        central={(r['panel'],r['bank'],r['cadence']):r['cell'] for r in base.REF.values() if r['arm']=='F'}
        def record(z,cell,day,refcell):
            i=0
            for j,ok in enumerate(z['ok']):
                e=[z['L'][i]] if ok else ['']
                if ok and 'errors' in z:e.extend(z['errors'][i,2].tolist())
                else:e.extend(['']*4)
                w.writerow([cell,day,z['units'][j],z['lap'][j],z['times'][j],int(ok),z['d'][j],z['raw'][j],*e,refcell])
                i+=int(ok)
        for key in old_files:
            r=base.REF[key];record(old(key),r['cell'],r['day'],central[r['panel'],r['bank'],r['cadence']])
        for arm in deep:
            for g in DAYS:
                for cad in (3.4,6.7):
                    for day in DAYS[g]:
                        cl=f"D81-{g}-{int(cad*10)}-{arm}"
                        record(neural(arm,g,day,cad),cl,day,cl)
    print('Scores saved',flush=True)
if __name__=='__main__':compact()
