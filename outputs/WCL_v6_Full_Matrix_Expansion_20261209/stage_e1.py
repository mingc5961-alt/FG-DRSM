"""Incremental E1 calibration shards and audits. Run under the top-level lock."""
import csv
import hashlib
import json
import os
import re
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import numpy as np
from revised_heads import HERE, p, features, zhang_delta, zhang_holds, regression_model
from cqr_development import calibration_mask
from progress_report import ProgressDisplay

STATE = HERE/'state'
OUT = HERE/'E1'
CAL = OUT/'calibration_v2'
DISPLAY = ProgressDisplay()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def atomic_json(path,data):
    p.jsonwrite(path,data)


def update(status,force=False,**fields):
    import fcntl
    now=time.monotonic()
    if not force and DISPLAY.last_update is not None and now-DISPLAY.last_update<DISPLAY.interval_s:return
    path = STATE/'progress.json'
    with (STATE/'display.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        info = json.loads(path.read_bytes())
        progress=re.search(r'(\d+)/(\d+)',status)
        if progress:
            count,total=map(int,progress.groups())
            sig=re.sub(r'\d+/\d+.*','',status).replace('训练或载入模型，已验收','已验收').strip()
            prev=info.get('rate_sample',{})
            if prev.get('label')!=sig or count<prev.get('first_count',0):
                prev=dict(label=sig,first_count=count,start_time=time.time())
            diff=count-prev['first_count']
            info['active_job_eta_min']=(max(0,total-count)*(time.time()-prev['start_time'])/(60*diff)) if diff>=3 else None
            info['rate_sample']=prev
        else:info['active_job_eta_min']=None
        info.update(status=status,**fields)
        atomic_json(path,info)
        DISPLAY.update(force=force)


def protocols():
    windows = json.loads((p.F3/'windows.json').read_bytes())
    dates = {u:p.pd.Timestamp(v['session']).date() for u,v in windows.items()}
    aircraft = {u:re.sub('^UAV','',str(v['uav']).strip().upper()) for u,v in windows.items()}
    if any(not x or not u.upper().startswith('UAV'+x+'_') for u,x in aircraft.items()):
        raise ValueError('机号归一结果与航次标识不一致')
    plan = {}
    for u in windows:
        past = [x for x in windows if dates[x]<dates[u]]
        cross = [x for x in past if aircraft[x]!=aircraft[u]]
        plan[u] = dict(day=str(dates[u]),uav=aircraft[u],past_days_only=past,
                       past_days_other_uav=cross,LODO=[x for x in windows if dates[x]!=dates[u]],sim_bank=[])
    if len(plan)!=181: raise ValueError('AMOVFLY cohort')
    atomic_json(OUT/'amov_protocols.json',plan)
    return plan


def calibrate(job):
    scene,seed,budget = job
    path = CAL/f'{scene}-{seed}-{budget}.npz'
    receipt = path.with_suffix('.json')
    version = digest(HERE/'revised_heads.py')
    if receipt.is_file() and path.is_file() and json.loads(receipt.read_bytes())==[version,digest(path)]:
        return path
    # The signed v6 calibration builder reconstructs dynamic KF from the paid
    # sequence and uses the archived route tokens. Preserve its prefix identities.
    import sys
    sys.path.insert(0,str(p.core.B))
    import pathb as pb
    archive = p.wp.DIR/f'cal-{scene}-{seed}-{budget}.npz'
    z = pb.source(archive)
    _,physical,_,route,_ = pb.geometry(z,p.core.PS,pb.flat,None)
    with np.load(archive) as arc:
        n = len(z['key'])
        parts = [z['anchor'],physical,route,z['mu0'],z['base'],
                 *(z[k] for k in ('mu_e','e2','ne','cost','mu_l','l2','nl')),arc['counts']]
        x = np.nan_to_num(np.column_stack([v.reshape(n,-1) for v in parts]),posinf=1e5,neginf=-1e5)
        times = p.closed.SLOTS[np.array(p.closed.calendar(budget))]+p.closed.COST
        j = np.searchsorted(times,arc['time'])
        np.testing.assert_allclose(times[j],arc['time'],atol=1e-10,rtol=0)
        np.testing.assert_array_equal(j%16,arc['uid'])
        ref = p.pd.read_csv(p.m.OUT/'cal'/f'{seed}-{scene}-{budget}.csv').query("center=='old'")
        np.testing.assert_array_equal(ref.key,arc['key'])
        cold = p.core.natural.holds(arc['kf'],[p.core.config()['default_width']])[0]
        p.write_npz(path,key=z['key'],uid=arc['uid'],seed=np.full(n,seed),src=z['src'],x=x,
                    zhang=arc['zhang'],order=j//16+1,cold=cold,L=z['L'])
    atomic_json(receipt,[version,digest(path)])
    return path


def audit(paths):
    blocks=defaultdict(list)
    for path in sorted(paths):
        with np.load(path) as f:
            for k in f.files: blocks[k].append(f[k])
    data={k:np.concatenate(v) for k,v in blocks.items()}
    keys,ix=np.unique(data['key'],return_index=True)
    if len(keys)!=1440 or hashlib.sha256(keys.tobytes()).hexdigest()!=p.LOCK['calibration_inputs']['prefix_keys_sha256']:
        raise ValueError('calibration key mismatch')
    d={k:v[ix] for k,v in data.items()}
    cal=calibration_mask(np.column_stack((d['seed'],d['uid'])))
    direct=regression_model().fit(d['x'],d['L'])
    model=regression_model().fit(d['x'][~cal],d['L'][~cal])
    scores=model.predict(d['x'][cal])-d['L'][cal]
    corrections={}
    pool=np.sort(scores)
    for source in range(4):
        child=np.sort(scores[d['src'][cal]==source])
        # Freeze uses the pooled quantile until the child has sufficient rank,
        # followed by a linear transition to the source-specific estimate.
        q0,q1,w=p.m.parameters(pool,child,.05)
        corrections[str(source)]=dict(count=len(child),pool=q0,group=q1,weight=float(w),subtract_s=(1-w)*q0+w*q1)
    import joblib
    model_path=CAL/'gbdt_v6.joblib'
    tmp=model_path.with_suffix('.tmp')
    joblib.dump(dict(direct=direct,cqr=model,corrections=corrections),tmp)
    os.replace(tmp,model_path)
    atomic_json(CAL/'gbdt_v6.json',dict(features=d['x'].shape[1],columns=['A','P','S','mu0','dynamic','mu_e','e2','ne','cost','mu_l','l2','nl','counts'],train_direct=1440,train_cqr=int(sum(~cal)),calibrate_cqr=int(sum(cal)),corrections=corrections,model_sha256=digest(model_path)))
    rows=[]
    for width in np.unique(np.r_[0,1e-14,np.geomspace(1e-14,.0625,60),p.wp.WIDTH[np.isfinite(p.wp.WIDTH)]]):
        old=zhang_holds(d['zhang'],np.full(len(ix),3),d['cold'],width)
        new=zhang_holds(d['zhang'],d['order'],d['cold'],width)
        for group,mask in [('all',np.ones(len(ix),bool)),('order1',d['order']==1),('order2',d['order']==2),('order3plus',d['order']>=3)]:
            for ver,holds in [('legacy',old),('corrected',new)]:
                life=d['L'][mask]
                rows.append(dict(width=width,version=ver,group=group,n=len(life),risk_pct=100*np.mean(holds[mask]>life+1e-8) if len(life) else np.nan,use_s=np.minimum(holds[mask],life).mean() if len(life) else np.nan))
    grid=p.pd.DataFrame(rows)
    p.csvwrite(CAL/'zhang_width_order.csv',grid)
    near=grid[(grid.group=='all')&(grid.width<=1e-14)]
    print(near.to_string(index=False),flush=True)
    near=near[near.version=='corrected']
    assert near.risk_pct.max()-near.risk_pct.min()<=100/1440+1e-12
    choices=grid[(grid.group=='all')&(grid.version=='corrected')&(grid.risk_pct<=5)]
    best=choices.sort_values(['use_s','width'],ascending=[False,True]).iloc[0]
    atomic_json(CAL/'zhang_v2.json',dict(nominal_width=best.width,cold='frozen Natural KF nominal width',risk_pct=best.risk_pct,use_s=best.use_s))


def main():
    CAL.mkdir(parents=True,exist_ok=True)
    protocols()
    jobs=[(g,s,b) for b,seeds in p.m.CAL.items() for s in seeds for g in p.m.SCENES]
    update('v6 动态特征与 Zhang 冷启动校准分片 0/8',True)
    paths=[]
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
        futures=[pool.submit(calibrate,j) for j in jobs]
        for f in as_completed(futures):
            paths.append(f.result())
            update(f'v6 动态特征与 Zhang 冷启动校准分片 {len(paths)}/8')
    if not all((CAL/k).is_file() for k in ('gbdt_v6.json','gbdt_v6.joblib','zhang_v2.json','zhang_width_order.csv')) or digest(CAL/'gbdt_v6.joblib')!=json.loads((CAL/'gbdt_v6.json').read_bytes())['model_sha256']:
        audit(paths)
    from fixed_replay import job,jobs
    plan=list(jobs())
    # Surface early errors before committing a full pool to the long queue.
    begin=time.monotonic()
    states={'E1 物理中心':dict.fromkeys(('C0','C1','C2','C10','C11'),'运行中'),
            'E1 期限头':dict.fromkeys(('T0','T1','T2','T3','T4','T5a','T6','T7','T8','T9'),'运行中'),
            'E1 中心与期限联合消融':dict.fromkeys(('C10+T7','C11+T8'),'运行中')}
    update(f'8 个校准分片已验收；固定前缀重放 0/{len(plan)}',True,method_status=states)
    # Prime immutable simulation indexes once for copy-on-write sharing.
    p.warm()
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
        pending=iter(plan)
        finished=0
        active={pool.submit(job,j) for j in [next(pending) for _ in range(min(len(plan),int(os.environ['WCL_WORKERS'])))]}
        while active:
            f=next(as_completed(active));active.remove(f)
            f.result()
            finished+=1
            nxt=next(pending,None)
            if nxt is not None:active.add(pool.submit(job,nxt))
            elapsed=time.monotonic()-begin
            update(f'固定前缀重放 {finished}/{len(plan)} 个评估单元；{len(active)} 个工作槽',
                   fixed_units_done=finished,fixed_units_total=len(plan),eta_s=elapsed/finished*(len(plan)-finished))
    update(f'已完成固定中心与期限头重放 {len(plan)}/{len(plan)}；等待其余实验臂和汇总验收',True,method_status={})



if __name__=='__main__':
    try:
        main()
    except Exception as error:
        update(f'E1 运行中断：{error}',True)
        raise
