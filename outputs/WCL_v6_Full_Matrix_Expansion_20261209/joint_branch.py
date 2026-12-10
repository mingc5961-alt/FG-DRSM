"""Upgrade only the end-to-end No-external tube to the empty-bank source stratum."""
import hashlib
import json
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from fixed_replay import HERE,OUT,CAL,p,LocalOnly,data_and_bank,jobs,write_arm
from e1_tables import strata
from stage_wireless import verify

def work(spec):
    scene,unit,mode=spec
    folder=OUT/'fixed_prefix'/scene/unit/mode
    version=hashlib.sha256((HERE/'fixed_replay.py').read_bytes()+(HERE/'revised_heads.py').read_bytes()+
                           (CAL/'gbdt_v6.json').read_bytes()+(CAL/'zhang_v2.json').read_bytes()).hexdigest()
    receipt=folder/'receipt.json'
    info=json.loads(receipt.read_bytes())
    if info.get('version')==version:return
    if info.get('version')!='5f018df5a8141d9b7067aed18ae8ea5446579c3b37d75669ff2804089cca9001':raise ValueError(spec)
    u,obs,ix,_,_,_,_=data_and_bank(scene,unit,mode)
    selected=set(ix);tracks=defaultdict(LocalOnly);holds=[];plans=[]
    policies=[q for q in p.GRID if q.arm==p.PS]
    for i,(uid,o) in enumerate(zip(u,obs)):
        tr=tracks[uid];mu,v=tr.update_kf(o.t,o.position)
        (plan,_),_,c=tr.paid(o,True,False,True)
        if i in selected:
            assert c['donor_count']==0
            plans.append(plan)
            holds.append([h for h,_ in p.core.sign(c,plan,o,mu,v,policies)])
    with np.load(folder/'C10.npz') as z:
        np.testing.assert_array_equal(z['plan'],plans)
        key=z['key'];life=z['life_s'];masks=strata(scene,unit,z)
    h=np.stack(holds).T
    info['sha256']['C10_T7']=write_arm(folder,'C10_T7',holds=h,keys=key,grid=[q.tag for q in policies])
    tab=HERE/'tables_csv/E1'/scene/unit/mode/'holds.csv.gz'
    df=p.pd.read_csv(tab,dtype={'workpoint':str})
    for label,mask in masks.items():
        delta=h[:,mask]-life[mask]
        sel=(df.method=='C10_T7')&(df.subgroup==label)
        np.testing.assert_array_equal(df.loc[sel,'workpoint'],[q.tag for q in policies])
        df.loc[sel,['risk_pct','effective_s','U_s','O_s','mean_hold_s']]=np.stack([
            100*(delta>1e-8).mean(1),np.minimum(h[:,mask],life[mask]).mean(1),np.maximum(-delta,0).mean(1),
            np.maximum(delta,0).mean(1),h[:,mask].mean(1)],axis=1)
    p.csvwrite(tab,df);info['version']=version;p.jsonwrite(receipt,info)

def main():
    verify('hash_before_E1_joint_source.txt')
    p.warm()
    cases=list(jobs())
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:list(pool.map(work,cases))
    verify('hash_after_E1_joint_source.txt')
    p.jsonwrite(HERE/'state/joint_source.json',dict(units=len(cases),method='C10_T7',donor_count=0))

if __name__=='__main__':main()
