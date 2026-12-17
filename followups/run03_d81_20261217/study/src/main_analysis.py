"""Only the three prespecified primary arms. No sensitivity, intermediate model or diagnostic runs."""
import analyze as stats
from analyze import *
import main_study as study
def configure(s):
    stats.TEST_N=s['pairs']
    stats.ALL=stats.OP=stats.CORE=study.ARMS
def analysis():
    lock,sig=study.signed_test();s=study.study()
    configure(s)
    assert read(L/'test_complete.json')['version']==sig
    fail=[dict(section='restore',reason='Native CPU center mismatch at update 1, passed with AVX2',source='cpu_discrepancy.json'),
          dict(section='restore',reason='Optional C7 event ZIP 404, archived event_sha matched',source='anchor_audit.csv'),
          dict(section='preflight',reason='Dependency and interface retries',source='EXPERIMENT_TRACKER.md'),
          dict(section='scope',reason='Old training queue intentionally ended after C4-81, before TEST',source='logs/transition.log')]
    if (N/'logs/adapter-cpu.json').exists():
        fail.append(dict(section='postflight',arm='C7-81',reason='GPU original disabled-base check differed. Equal after freezing both. CPU exact. No retraining. Allocator peak missing.',source='logs/adapter-cpu.json'))
    for p in sorted(list((N/'logs').glob('failure*'))+list((N/'staging/quarantine').glob('**/failure.json'))):
        fail.append(dict(section='execution',reason=p.name,source=str(p.relative_to(N))))
    for x in rows(N/'check_groups.csv'):
        if x['passed']=='0':fail.append(dict(section='CHECK',reason='risk upper bound or uncertain',**x))
    for a,x in read(N/'choice_lock.json')['choices'].items():
        if not x['tune_ok']:fail.append(dict(section='TUNE',arm=a,reason='no feasible scale'))
    pos=frame('results/positive_o').set_index(['panel','arm','clock']).p95_positive_O.to_dict()
    contrasts=[]
    for kind,src,target,group in [('center','center','center_summary',['panel','horizon']),
             ('hold','hold','hold_summary',['panel','clock']),('edf','edf','edf_summary',['panel','clock']),
             ('strata','strata','turn_strata',['panel','stratum','horizon'])]:
        data=frame(src+'_by_seed')
        emit(target,summarize(data,group,kind,contrasts,fail,pos))
    matched_support(frame('frontier_by_seed'),fail)
    emit('contrasts',contrasts)
    for z in contrasts:
        if z['uncertain']:fail.append(dict(**z,reason='nonfinite or bootstrap range below threshold'))
    emit('failures',fail)
    print(v.now(),'Main comparisons',len(contrasts),flush=True)
def validate():
    lock,ver=study.signed_test();s=study.study();n=s['pairs']
    rec=read(L/'test_complete.json')
    assert rec['n']==12*n and rec['index']==sha(R/'test_index.csv') and rec['history']==sha(N/'history_regression.csv')
    idx=frame('results/test_index');keys=['panel','seed','arm','clock']
    assert len(idx)==12*n and not idx.duplicated(keys).any() and set(idx.arm)==set(study.ARMS)
    assert frame('history_regression').matched.sum()==2*n
    for src,m in [('hold_by_seed','OPEN'),('edf_by_seed','EDF')]:
        x=frame(src);z=idx[idx['mode']==m].merge(x,on=keys,validate='one_to_one',suffixes=['','_audit'])
        assert len(z)==len(x)==6*n
        for k in ['scale','events','effective','delay_ms']+(['mbps','min_user'] if m=='EDF' else []):
            np.testing.assert_allclose(z[k],z[k+'_audit'],atol=1e-6 if k in ['effective','mbps','min_user'] else 0,rtol=0)
    u=frame('edf_by_uav')
    assert len(u)==6*n*16 and not u.duplicated(keys+['uid']).any()
    g=u.groupby(keys)
    assert g.size().eq(16).all() and g.fixes.sum().eq(849).all() and g.scored.sum().eq(803).all()
    b=frame('edf_by_seed').set_index(keys).sort_index()
    np.testing.assert_allclose(g.bits.sum()/180e6,b.mbps,atol=1e-6,rtol=0)
    np.testing.assert_allclose(g.bits.min()/180e6,b.min_user,atol=1e-6,rtol=0)
    h=frame('hold_summary');f=frame('hold_frontier');m=h.merge(f,on=['panel','arm','scale'],validate='one_to_one')
    assert len(m)==6
    for k in ['T','R_pct']:np.testing.assert_allclose(m[k+'_x'],m[k+'_y'],atol=1e-9,rtol=0)
    q=frame('contrasts')
    assert not q.duplicated(['section','panel','clock','horizon','stratum','left','right','metric']).any()
    assert q.loc[q.uncertain==1,['lo95','hi95']].isna().all().all()
    assert not q.loc[(q.both_risk_ok!=1)&(q.section=='edf'),'supported_left_advantage'].eq(1).any()
    assert frame('equal_risk').query('valid_pct < 95').lo95.isna().all()
    assert frame('center_by_seed').n.eq(803).all()
    for name,need in [('history_regression',2*n),('center_by_seed',36*n),('center_summary',36),('hold_summary',6),
                      ('edf_summary',6),('hold_frontier',54),('turn_strata',288),('calibration',2),('training_manifest',2)]:
        assert len(frame(name))==need,name
    timing=[]
    for stage in ['TUNE','CHECK']:
        for path in sorted((N/'staging'/stage/'receipts').rglob('*.json')):
            r=read(path)
            assert study.receipt(r['job'])['checksum']==r['checksum']
            timing.append(dict(stage=stage,arm=r['job']['arm'],**{k:r[k] for k in ['cpu_s','wall_s','size','peak_rss_mib']}))
    d=pd.DataFrame(timing)
    assert 512<=(d.stage=='TUNE').sum()<=2560 and (d.stage=='CHECK').sum()==512
    resources=pd.concat([d,idx[d.columns]]).groupby(['stage','arm']).agg(n=('size','size'),cpu_hours=('cpu_s',lambda v:v.sum()/3600),
      mean_wall_s=('wall_s','mean'),max_wall_s=('wall_s','max'),mean_payload_bytes=('size','mean'),payload_bytes=('size','sum'),
      peak_rss_mib=('peak_rss_mib','max')).reset_index()
    emit('results/resources',resources.to_dict('records'))
    save(R/'verified.json',dict(design=study.study(),test_lock=ver,test_cells=len(idx),historical_F=2*n,
        opportunities=len(idx)*849,scored=len(idx)*803,edf_users=len(u),dev_cells=len(d),utc=v.now(),contrasts=len(q),bootstrap=bt.B,
        csv=signed(sorted(N.glob('*.csv')))))
    print(v.now(),'Main data verification passed',flush=True)
if __name__=='__main__':analysis();validate()
