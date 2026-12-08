"""Check v6 default against all stage-2 validation receipts; no other seed input."""
import hashlib
import json
import sys
from pathlib import Path
from service_v6 import V6Service, core

D = Path(__file__).resolve().parent
ROOT = D.parents[1]
STAGE2 = D.parent / 'WCL_v5_PathB_Stage2_Loop_20261208'
def main():
    rows = []
    for seed in range(819974, 819979):
        for scene in ('R16', 'M8'):
            world_file = ROOT/'work/local_dec02_engine/world_cache'/f'physical-v1-{seed}-{scene}.npz'
            assert world_file.is_file()
            world = core.closed.world_for(scene, seed)
            for budget in (433,849):
                receipts = STAGE2/'worlds'/f'{scene}-{seed}-{budget}.csv.gz'
                svc = V6Service(budget)
                records = core.pd.read_csv(receipts)
                records = records[records.policy == svc.policy.tag].reset_index(drop=True)
                assert len(records)==budget
                agenda = core.closed.calendar(budget)
                expiry = [0.]*16
                origin = [0.]*16
                zeros = 0
                for i,(tick,row) in enumerate(zip(agenda, records.itertuples())):
                    uid = i if i<16 else min(range(16),key=lambda u:(expiry[u],origin[u],u))
                    end = float(core.closed.SLOTS[tick]+core.closed.COST)
                    assert (uid,tick,i)==(row.uid,row.tick,row.receipt)
                    issue = svc.buy(uid,world.observe(uid,end))
                    assert svc.tracks[uid].key.hex()==row.prefix
                    assert core.closed.signature(issue.center)==row.center_hash and issue.hold==row.hold
                    expiry[uid],origin[uid]=end+issue.hold,end
                    zeros += issue.hold==0
                rows.append(dict(seed=seed,scene=scene,budget=budget,matched=len(records),zero=int(zeros),
                                 receipts_sha256=hashlib.sha256(receipts.read_bytes()).hexdigest()))
    dependencies=set()
    for mod in list(sys.modules.values()):
        f=getattr(mod,'__file__',None)
        if f:
            p=Path(f).resolve()
            if p.is_relative_to(ROOT) and p.suffix=='.py':
                dependencies.add(p.relative_to(ROOT).as_posix())
    assert sum(r['matched'] for r in rows)==12820
    audit_path = D/'deployment_audit.json'
    if audit_path.exists():
        assert json.loads(audit_path.read_bytes())['runs'] == rows
        print('Validated 12,820 receipts')
        return
    audit_path.write_text(json.dumps(dict(
        runs=rows, receipts_matched=12820, seed_range=[819974,819978],
        loaded_workspace_python=sorted(dependencies)),indent=2),encoding='utf8')
if __name__=='__main__':main()

