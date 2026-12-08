from model import *
import json
import pandas as pd
def main():
    checks=[]
    v3=OUT.parent/'V3融合验证_20261207/radio/runs'
    for scene,budget in [('R16',849),('M8',433)]:
        seed=819963
        tr=pd.read_csv(v3/f'{scene}-{seed}-fixed{budget}-earlierCenterNewHead.csv.gz')
        world=closed.world_for(scene,seed);tracks=[Track() for _ in range(16)]; passed=0
        for r in tr.itertuples():
            obs=world.observe(r.uid,float(closed.SLOTS[r.tick]+closed.COST))
            (center,_),name,_=tracks[r.uid].paid(obs)
            assert name==r.choice
            passed+=closed.signature(center)==r.center_hash
        assert passed==len(tr),(scene,passed,len(tr))
        checks.append(dict(scene=scene,budget=budget,centers_matched=passed,archived='earlierCenterNewHead'))
    assert parameters([1.]*200,[9.],.05)==(1,0.,0.)
    assert 0<parameters([1.]*200,[2.]*50,.05)[2]<1
    assert parameters([1.]*200,[2.]*150,.05)[2]==1
    (OUT/'center_audit.json').write_text(json.dumps(checks,indent=2),encoding='utf8')
if __name__=='__main__':main()
