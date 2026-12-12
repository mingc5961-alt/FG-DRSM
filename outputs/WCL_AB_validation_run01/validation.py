from calibration import *
from development import checks
from flight import panel_days,replay
from heads import simple
from engine import array_gain
import csv
def formula():
    # Only the held-out fit seeds. Select one joint matrix radius and one
    # independent secondary multiplier on the complete plan lifetime.
    A=[];S=[];H=[];Y=[]
    for seed in range(9613024,9613032):
        for scene in ['R16','M8']:
            with np.load(D/f'fit/{scene}-{seed}.npz') as z:
                a,_,s=z['X'][:,:252].reshape(-1,3,21,2,2).transpose(1,0,2,3,4)
                A.append(a);S.append(s);H.append(z['hold']);Y.append(z['y'])
    a,s,h,y=map(np.concatenate,(A,S,H,Y))
    ratios=np.divide(y,h,out=np.full(len(h),np.inf),where=h>0)
    plan=float(np.quantile(ratios,.05,method='lower'))
    # Joint radius includes the localization anchor once.
    lo,hi=.02,20.
    for _ in range(12):
        q=(lo+hi)/2
        d=p.m.m4.issue_values(np.zeros((len(a),21,2)),np.zeros_like(a),a+s,q)
        if (d>y+1e-8).mean()>.05:lo=q
        else:hi=q
    store(D/'formula.json',dict(ANCHOR_JOINTCAL=hi,PLAN_CAL=plan,n=len(h)))
def smoke():
    checks()
    p.warm();w=world_for('R16',9613000)
    obs=[w.observe(0,.0031+3.4*i) for i in range(6)]
    cells=list(csv.DictReader(open(D/'plan/matrix.csv',encoding='utf-8-sig')))
    heads={}
    for r in cells:
        key=tuple(r[k] for k in ('method','variant','center_sources','head_sources','lap_hint'))
        if key in heads or r['variant'] in ('PLAN_CAL','ANCHOR_JOINTCAL'):continue
        model=Head(r,1.,trees())
        seq=[model.buy(0,o) for o in obs]
        assert all(0<=v.hold<=10 for v in seq)
        heads[key]=[p.closed.signature(v.center) for v in seq]
    assert len({tuple(v) for k,v in heads.items() if k[1:3]==('BASE','EL') and k[-1]=='ON'})==1
    for method in ['F','Q','K']:
        h=Head(row(method,'R16'));seq=[h.buy(0,o) for o in obs]
        changed=w.positions[0,900:].copy();w.positions[0,900:]+=500.
        h=Head(row(method,'R16'));other=[h.buy(0,o) for o in obs]
        w.positions[0,900:]=changed
        for i,j in zip(seq,other):
            assert i.hold==j.hold
            np.testing.assert_array_equal(i.center,j.center)
    for arr in [(32,32),(16,32),(16,16)]:
        ray=np.array([[0.,0.]])
        np.testing.assert_allclose(array_gain(ray,ray,arr),np.prod(arr))
        assert array_gain(ray,np.array([[.25,0.]]),arr)[0]<np.prod(arr)/2
    for mode in ['FAMILY_HOLD','WRONG_FAMILY','COHERENT_WRONG']:
        stress.install(mode,0)
        h=Head(row('F','R16'))
        for o in obs:h.buy(0,o)
    reset_bank()
    print('variant histories',len(heads),'passed',flush=True)
    for dataset in ('AMOV','IDF'):
        slots=panel_days(dataset);print(dataset,len(slots),sum(map(len,slots.values())),flush=True)
    with open(D/'smoke_report.md','w') as f:
        print('# 开发检查\n\n首出、权重回退、激活边界、阵列轴向增益、已付观测的未来替换检查通过。',file=f)
        print('在拟合世界抽检了',len(heads),'组方法和来源组合。详见 validation.log。',file=f)
def probe(i):
    r=i
    start=time.process_time()
    if r['panel'] in ('AMOV','IDF'):
        a,e,s=replay(r,1,1.)
    else:
        a,e,s=run(r,9613000,1.,True)
    return dict(cell_id=r['cell_id'],block=r['block'],method=r['method'],panel=r['panel'],budget=r['budget'],delay=r['delay'],
                events=len(e),cpu_s=time.process_time()-start)
def probes():
    cells=list(csv.DictReader(open(D/'plan/matrix.csv',encoding='utf-8-sig')))
    seen=set();chosen=[]
    for r in cells:
        k=r['block']
        if k=='DEPLOY':k+=r['method']+r['schedule']
        if k=='REAL_OPEN':k+=r['panel']+r['bank']
        if k=='REAL_RADIO':k+=r['panel']
        if k=='RF':k+=r['recovery_ms']+r['pilot']
        if k=='WIDTH':k+=r['aperture']
        if k=='OOD':k+=r['bank']+r['shift']
        if k=='FORMULA':k+=r['variant']
        if k=='SERVICE':k+=r['delay']+r['load_mbps']
        if k in seen:continue
        seen.add(k);chosen.append(r)
    with ProcessPoolExecutor(8) as pool:
        rows=list(pool.map(probe,chosen))
    pd.DataFrame(rows).to_csv(D/'development_probes.csv',index=False)
if __name__=='__main__':
    smoke();formula()
    if 'probes' in sys.argv:probes()
