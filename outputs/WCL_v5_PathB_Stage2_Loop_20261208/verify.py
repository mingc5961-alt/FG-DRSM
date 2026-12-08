"""Final deliverable and invariance checks (all writes under the stage-2 directory)."""
from pathb_edf_service import *
from PIL import Image
def verify():
    worlds=pd.read_csv(D/'world_metrics.csv')
    assert set(worlds.seed)==set(TEST) and set(worlds.scene)==set(SCENES)
    assert len(worlds)==520 and not worlds.duplicated(['scene','seed','budget','policy']).any()
    for (g,s,b),v in worlds.groupby(['scene','seed','budget']):
        assert len(v)==(45 if b==849 else 7)
        assert np.allclose(v.sensing_s,b*.0031)
    ct=pd.read_csv(D/'stage2_849_contrasts.csv')
    assert len(ct)==24 and set(ct.reference)=={NAT,BLIND,STRAT,OLD} and ct.valid_boot_pct.between(0,100).all()
    assert len(pd.read_csv(D/'stage2_849_frozen.csv'))==20
    assert len(pd.read_csv(D/'stage2_849_points.csv'))==90
    s=pd.read_csv(D/'stage2_433_summary.csv')
    assert len(s)==14 and (s[[f'src{i}_zero' for i in range(4)]].sum(1)==s.zero_total).all()
    for r in s.itertuples():
        assert sum(getattr(r,f'src{i}_n') for i in range(4))==2050
    im=Image.open(D/'stage2_849_frontier.png');im.verify()
    manifest=F/'formal_freeze.sha256'
    ok=bad=missing=0
    for line in manifest.read_text(encoding='utf-8-sig').splitlines():
        h,f=line.split(maxsplit=1);p=F.parents[1]/f
        if not p.is_file():missing+=1
        elif sha(p)==h:ok+=1
        else:bad+=1
    out=f'ok={ok}, bad={bad}, missing={missing}'
    (D/'hash_after.txt').write_text(out+'\n',encoding='utf8')
    assert (ok,bad,missing)==(49,0,0) and (D/'hash_before.txt').read_text(encoding='utf-8-sig').strip()==out
    print(out,flush=True)
if __name__=='__main__':verify()

