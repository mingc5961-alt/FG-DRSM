"""Verify all matrices and exported tables. Resource accounting includes development simulations."""
from analyze import *
import xml.etree.ElementTree as ET
from PIL import Image
def inspect(dev):
    sample=[]
    for stage in ['FIT','TUNE','CHECK']:
        items=sorted((N/'staging'/stage/'receipts').rglob('*.json'))
        for file in items:
            x=read(file)
            s=x['job']
            assert digest(s)==x['signature'] and s['stage']==stage
            assert digest({k:a for k,a in x.items() if k!='checksum'})==x['checksum']
            assert s['version']==(sha(N/'choice_lock.json') if stage=='CHECK' else dev)
            sample.append(dict(stage=stage,arm=s['arm'],**{k:x[k] for k in ['cpu_s','wall_s','size','peak_rss_mib']}))
    d=pd.DataFrame(sample)
    assert (d.stage=='FIT').sum()==256 and (d.stage=='CHECK').sum()==2560 and 2560<=(d.stage=='TUNE').sum()<=12800
    q=frame('results/test_index')
    assert len(q)==19584 and q.stage.eq('TEST').all()
    x=pd.concat([d,q[d.columns]])
    a=x.groupby(['stage','arm']).agg(n=('size','size'),cpu_hours=('cpu_s',lambda v:v.sum()/3600),
        mean_wall_s=('wall_s','mean'),max_wall_s=('wall_s','max'),mean_payload_bytes=('size','mean'),payload_bytes=('size','sum'),
        peak_rss_mib=('peak_rss_mib','max')).reset_index()
    emit('results/resources',a.to_dict('records'))
    return len(d)
def final():
    from test_matrix import locked
    lock,ver=locked()
    checked=read(L/'test_complete.json')
    assert checked['version']==ver and checked['index']==sha(R/'test_index.csv') and checked['history']==sha(N/'history_regression.csv')
    assert read(L/'first48.json')['index_sha']==sha(R/'first48_index.csv')
    for p,h in read(L/'fit.json')['inputs'].items():assert sha(p)==h,p
    meta=read(C/'D1.json')
    for p,h in {**meta['source'],**meta['files']}.items():assert sha(p)==h,p
    for f,h in read(C/'D81/manifest.json')['files'].items():assert sha(C/'D81'/f)==h
    for a in TRAINED+MATCH:
        profile=read(M/a/'training.json')
        assert profile['key']==digest(read(M/a/'config.json'))
        z=np.load(M/a/'steps_epoch_n_loss_grad.npy')
        assert len(z)==profile['steps'] and np.isfinite(z).all() and z[:,1].sum()==profile['train_size']*profile['epochs']
        if a.startswith('C7'):assert profile['adapter_max_change']>0 and profile['tensor_count']==4
    for fam,expected in [('C7',62976),('C4',252544)]:
        assert sum(read(M/a/'training.json')['steps'] for a in TRAINED if a.startswith(fam))==expected
    ndev=inspect(sha(L/'development.json'))
    idx=frame('results/test_index')
    assert all(idx.clock.value_counts()[k]==x for k,x in zip(['NA']+CLOCKS_TEST,[5760,5760,2688,2688,2688]))
    keys=['panel','seed','arm','clock']
    for name,part in [('edf_by_seed','EDF'),('hold_by_seed','OPEN')]:
        d=frame(name)
        d=d[d.arm!=DIAG]
        z=idx[idx['mode']==part].merge(d,on=keys,validate='one_to_one',suffixes=['','_audit'])
        assert len(z)==len(d)==(5760 if part=='OPEN' else 13824)
        for m in ['scale','events','effective','delay_ms']+(['mbps','min_user'] if part=='EDF' else []):
            np.testing.assert_allclose(z[m],z[m+'_audit'],rtol=0,atol=1e-6 if m in ['effective','mbps','min_user'] else 0)
    u=frame('edf_by_uav')
    assert len(u)==13824*16 and not u.duplicated(keys+['uid']).any()
    grp=u.groupby(keys,sort=True)
    assert grp.size().eq(16).all() and grp.fixes.sum().eq(849).all() and grp.scored.sum().eq(803).all()
    b=frame('edf_by_seed').set_index(keys).sort_index()
    np.testing.assert_allclose(grp.bits.sum()/180e6,b.mbps,atol=1e-6,rtol=0)
    np.testing.assert_allclose(grp.bits.min()/180e6,b.min_user,atol=1e-6,rtol=0)
    h=frame('hold_summary')
    d=frame('hold_frontier')
    match=h.merge(d,on=['panel','arm','scale'],validate='one_to_one')
    assert len(match)==32
    for k in ['T','R_pct']:np.testing.assert_allclose(match[k+'_x'],match[k+'_y'],rtol=0,atol=1e-10)
    q=frame('contrasts')
    assert not q.duplicated(['section','panel','clock','arm','horizon','stratum','left','right','metric']).any()
    assert not q.loc[q.uncertain==1,['lo95','hi95']].notna().any().any()
    assert not q.loc[(q.both_risk_ok!=1)&(q.section=='edf'),'supported_left_advantage'].eq(1).any()
    assert frame('equal_risk').query('valid_pct < 95').lo95.isna().all()
    assert frame('center_by_seed').n.eq(803).all()
    for name,amount in [('history_regression',1920),('center_by_seed',34560),('center_summary',180),('hold_summary',32),
                        ('edf_summary',72),('hold_frontier',288),('turn_strata',1440),('calibration',15),('training_manifest',12)]:
        assert len(frame(name))==amount,name
    for f in sorted((N/'figures').glob('*.svg')):
        tree=ET.parse(f);assert not any(x.tag.endswith('}image') for x in tree.iter())
        assert f.with_suffix('.pdf').read_bytes()[:4]==b'%PDF'
        with Image.open(f.with_suffix('.png')) as im:
            assert im.width>=4000 and im.height>1800
            im.verify()
    assert len(list((N/'figures').glob('*.svg')))==4
    for f in ['freeze_before.txt','freeze_after.txt','freeze_final.txt']:
        assert all(f'ok={n}, bad=0, missing=0' in (N/f).read_text() for n in (49,128))
    rec=dict(test_sha=ver,readback=19584,opportunities=19584*849,scored=19584*803,edf_worlds=13824,edf_users=13824*16,
             dev_plus_fit=ndev,history=1920,utc=v.now(),contrasts=len(q),paired_bootstrap=bt.B,
             csv=signed(sorted(N.glob('*.csv'))),figures=signed(sorted((N/'figures').glob('*'))))
    save(R/'verified.json',rec)
    print(v.now(),'verified tables, locks, training, plots, receipts, ledger',ndev,'development and FIT cells',flush=True)
if __name__=='__main__':final()
