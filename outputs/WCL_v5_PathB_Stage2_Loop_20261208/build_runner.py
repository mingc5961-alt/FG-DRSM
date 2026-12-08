"""Use the frozen ledger loop verbatim. Changes stay in the new directory."""
from pathlib import Path
D=Path(__file__).resolve().parent
src=(D.parent/'WCL_v5_Fix123/closed_grid.py').read_text(encoding='utf8')
s=src[src.index('    K=len(ps)'):src.index('    if combined:\n        extra_rows=')]
def replace(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new)
replace('empty=[Track()', 'empty=[OnlineTrack()')
replace("need_sources=any(p.arm!='blind' for p in active)", "need_sources=True\n            kf_mu,kf_var=track.update_kf(obs.t,obs.position)")
replace('deadlines(c,plan,obs.covariance,src,[ps[k] for k in subset])','sign(c,plan,obs,kf_mu,kf_var,[ps[k] for k in subset])')
replace('for j,tick in enumerate(closed.calendar(budget)):', '''for j,tick in enumerate(closed.calendar(budget)):
        if j%100==0:
            (D/'worlds'/f'{scene}-{seed}-{budget}.progress').write_text(str(j),encoding='ascii')''')
# No calls to archive grid.run, and no inherited development/confirmation entry point.
start="""from pathb_edf_service import *
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from model import truth,geometry,CENTERS

def run(job):
    scene,seed,budget=job
    assert seed in TEST and scene in SCENES and budget in (433,849)
    assert json.loads((D/'online_audit.json').read_bytes())['passed']
    target=D/'worlds'/f'{scene}-{seed}-{budget}.csv'
    if target.exists():return
    archived=PRE.parents[1]/'work/local_dec02_engine/world_cache'/f'physical-v1-{seed}-{scene}.npz'
    assert archived.is_file()
    world=closed.world_for(scene,seed)
    ps=policies(budget)
"""
end="""    save(target,frame)
    print('done',scene,seed,budget,len(ps),round(perf_counter()-started,1),flush=True)

if __name__=='__main__':
    (D/'worlds').mkdir(exist_ok=True)
    jobs=[(g,s,b) for s in TEST for b in (433,849) for g in SCENES]
    with ProcessPoolExecutor(int(sys.argv[1])) as pool:
        list(pool.map(run,jobs))
"""
(D/'runner.py').write_text(start+s+end,encoding='utf8')

