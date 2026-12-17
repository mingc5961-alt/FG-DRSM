"""Test summary and illustration programs on artificial arrays in an ephemeral directory only."""
import tempfile
from analyze import *
import analyze as ana
import figures as fg
import main_figures as mg
import main_study
import main_analysis
main_analysis.configure(main_study.study())
OP=ana.OP; ALL=ana.ALL;CORE=ana.CORE;CLOCKS_TEST=['HIST']
def synthetic():
    rng=np.random.default_rng(101)
    seeds=np.arange(192)
    def validate(d):
        d=d.sort_values("seed")
        assert np.array_equal(d.seed,seeds)
        return d
    ana.ordered=validate
    orig=ana.curve_est
    def mapping(panel,records,frontier):
        z=records.copy()
        # The routine checks the fixed 192 consecutive integer keys internally.
        z['seed']=9624000+z.seed
        return orig(panel,z,frontier)
    ana.curve_est=mapping
    pos={};s={k:[] for k in ['center','hold','edf','frontier','strata']}
    for panel in PANELS:
        for j,a in enumerate(OP):
            x=rng.normal(0,.05,192)
            base=dict(seed=seeds,arm=a,panel=panel,n=803)
            if a!=DIAG:
                for horizon in [1,2,3,5,7,10]:
                    y=horizon*(1+x+j/20)
                    z=pd.DataFrame(dict(base,horizon=horizon,sse=803*y**2,angle=y*.6,radial=y*.3,hit_n=np.floor(803-y*10)))
                    s['center'].append(z)
                    if horizon==3:
                        for label in ['fix1-3','fix4-8','fix9-16','fix17+','turn0','turn1','turn2']+(['repeat','aperiodic'] if panel=='M8' else []):
                            s['strata'].append(z.assign(stratum=label,angle_sum=z.angle*z.n,radial_sum=z.radial*z.n))
            for c in ['NA']+([] if a==DIAG else CLOCKS_TEST if a in CORE else ['HIST']):
                m=1.5-.025*j+x
                obj=dict(base,clock=c,scale=1,tune_ok=1,check_ok=1,risk_ok=1,delay_ms=1,events=rng.integers(0,j+7,192),effective=m*803,T=m,
                         mean_L=m+3,mean_d=m+.05,U=3.,O=.05,zero=.1,capped=.12)
                pos[panel,a,c]=.7
                if c=='NA':
                    s['hold'].append(pd.DataFrame(obj))
                    for factor in GRID:
                        s['frontier'].append(pd.DataFrame(dict(base,scale=factor,events=(np.asarray(obj['events'])*factor**3).astype(int),effective=m*803*factor)))
                else:
                    obj.update(mbps=600-j*9+x*20+rng.normal(0,10),min_user=20+x,capacity_mbps=600-j*5+x,
                               p95_gap=5+x,mean_gap=4+x,tail_bits=3000+x,active_s=100+x,no_plan_s=72,empty_s=3,bad_s=1+x,
                               permitted_s=103+x,available_s=175,overlap=0,over_next_start=0)
                    s['edf'].append(pd.DataFrame(obj))
    cons=[];fail=[]
    for k,target,labels in [('center','center_summary',['panel','horizon']),('hold','hold_summary',['panel','clock']),
                             ('edf','edf_summary',['panel','clock']),('strata','turn_strata',['panel','stratum','horizon'])]:
        d=pd.concat(s[k],ignore_index=True)
        emit(target,summarize(d,labels,k,cons,fail,pos))
        
    emit('contrasts',cons);emit('failures',fail)
    matched_support(pd.concat(s['frontier'],ignore_index=True),fail)
    mg.N=fg.N
    mg.main()
    import importlib.util
    spec=importlib.util.spec_from_file_location('local_report',P/'main_report.py')
    rp=importlib.util.module_from_spec(spec);spec.loader.exec_module(rp)
    rp.N=ana.N
    def context(file):
        if file=='fit_diagnostics':
            return pd.DataFrame([dict(panel=p,arm=a,rmse=1,angle=1,hit=.5) for p in PANELS for a in MATCH+['C4-8','C7-8']])
        if file=='calibration':return pd.DataFrame([dict(arm=a,q05=1.,n=432) for a in OP])
        if file=='training_manifest':return pd.DataFrame([dict(arm=a,steps=1,external=1,development=1,seconds=1,peak_mib=1,epochs=4,lr=.1) for a in TRAINED+MATCH])
        if file=='history_regression':return pd.DataFrame({'matched':np.ones(384)})
        if file=='latency':return pd.DataFrame([dict(arm=a,P50_ms=1,P95_ms=1,P99_ms=1,rss_peak_mib=1,sibling_max=0) for a in CORE])
        if file=='check_groups':return pd.DataFrame([dict(arm=a,panel=g,mode=m,upper95=.01) for a in ALL for g in PANELS for m in ('OPEN','EDF')])
        return frame(file)
    rp.frame=context
    rp.read=lambda p:{'scales':{a:1 for a in ALL},'dev':{'design':{'pairs':192}},'qualified':{a:dict(tune_ok=1,check_ok=1,risk_ok=1) for a in ALL},
                    'choices':{a:{'scale':1} for a in ALL},'model':'mock','core':1,'siblings':[1],'cuts':[20.,45.],'epochs_log':[{'loss':1.}]}
    rp.report()
    assert (ana.N/'REPORT.md').stat().st_size>10000
    print('Synthetic report structurally OK')
    print('PASS synthetic summary and figures',len(cons),flush=True)
    if '--preview' in sys.argv:
        from PIL import Image,ImageDraw
        for img in (fg.N/'figures').glob('*.png'):
            im=Image.open(img);im.thumbnail((820,600))
            draw=ImageDraw.Draw(im)
            draw.rectangle([im.width-135,1,im.width,17],fill='white')
            draw.text((im.width-130,2),'SYNTHETIC LAYOUT TEST',fill='red')
            im.save(P.parent/'staging'/('mock-primary-'+img.name))
if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='mock-',dir=N/'staging') as temp:
        ana.N=fg.N=Path(temp)
        synthetic()
