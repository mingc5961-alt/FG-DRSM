"""Validate archived outputs before appending new methods. Run in the B5 environment."""
from d81_flights import *
from collections import defaultdict
import baseline as base, pandas as pd, importlib.util
def load_source(name,file):
    spec=importlib.util.spec_from_file_location(name,file)
    m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m
    spec.loader.exec_module(m)
    return m
paired=load_source('paired',N/'src/paired.py')
analyze=load_source('study03_analyze',N/'src/analyze.py')
from study_config import GRID
R=FL/'results'
spec=importlib.util.spec_from_file_location('run02_report',OLD/'report.py')
b5=importlib.util.module_from_spec(spec);spec.loader.exec_module(b5)
oldarms=['F','K','DQ','CQR','SL','SE']; deep=['C4-81','C7-81']
banks=dict(AMOV=['PAST_OTHER_UAV','PAST_DAY','NO_BANK'],IDF=['SIM_BANK','PAST_DAY','NO_BANK'])
counts={('AMOV',3.4):9050,('IDF',3.4):4706,('AMOV',6.7):4706,('IDF',6.7):2393}
def export(k,rs):
    v.table(R/(k+'.csv'),list(rs))
def unpack(path):
    with np.load(path,allow_pickle=False) as z:
        a={k:z[k] for k in z.files}
    a['m']=json.loads(str(a.pop('meta')))
    return a
def old(key):
    z=unpack(base.BASE/(key+'.npz'));m=z['m'];a=m['summary']
    assert m['task']==base.MAN[key] and m['source']==sha(FL/'baseline.py')
    assert sha(base.BASE/(key+'.zst'))==base.SUM[key]==m['check']['event_sha']
    assert a['flights']==base.UNITS[key]
    assert all(m['check'][x]==1 for x in ['event_match','flight_match','centers_match','prefix_match','count_match'])
    assert all(m['check'][k]==0 for k in m['check'] if k.endswith('_delta'))
    return z
def neural(arm,g,day,cad):
    out=defaultdict(list);rad=[];sigs={}
    for unit in DAYS[g][day]:
        job=(arm,g,day,unit,'FROZEN',cad)
        z=unpack(dest(job));m=z['m']
        assert str(z['stamp'])==v.digest([job,VER,sha(FL/'d81_flights.py')])
        assert m['lock']==VER and m['retrieval_violations']==0 and not m['donors']
        assert m['scale']==LOCK['scales'][arm] and m['delay']==CLOCKS[arm[:2]]
        assert m['truth_sha']==rawsha(z['truth'])
        assert m['arm']==arm and m['day']==day and m['unit']==unit and m['panel']==g and m['cadence']==cad
        np.testing.assert_array_equal(scoring.issued(z['raw'],m['scale']),z['d'])
        rad.append(dict(m['radio'],unit=unit));sigs[unit]=[m['obs_sha'],m['truth_sha']]
        for k in ('times','ok','raw','L','lap','d','errors','centers','truth'):out[k].append(z[k])
        out['units'].append(np.repeat(unit,len(z['times'])))
    merged={k:np.concatenate(a) for k,a in out.items()}
    merged['m']=dict(summary=dict(flights=rad,delay_s=m['delay'],input_signatures=sigs))
    return merged
def validation(g,bank,cad,day,arm,z,ref):
    a=z['m']['summary'];b=ref['m']['summary'];ok=z['ok']
    for k in ['ok','units','times','lap']:np.testing.assert_array_equal(z[k],ref[k])
    assert [r['duration_s'] for r in a['flights']]==[r['duration_s'] for r in b['flights']]
    assert [r['unit'] for r in a['flights']]==DAYS[g][day]
    if arm in deep or arm=='F':
        assert a['input_signatures']==b['input_signatures']
        np.testing.assert_array_equal(z['truth'],ref['truth'])
        np.testing.assert_allclose(scoring.errors(z['centers'][ok],z['truth']),z['errors'],rtol=0.,atol=1e-12)
    if arm in oldarms:
        assert a['centers']==b['centers'] and a['prefix_hash']==b['prefix_hash']
        np.testing.assert_array_equal(z['L'],ref['L'])
        z['errors']=ref['errors']
        if arm=='F':
            assert a['delay_s']==CLOCKS['F'] and z['m']['task']['factor']==LOCK['scales']['F']
    assert np.all(np.isfinite(z['errors']))
def row(z,mask=None):
    ok=z['ok'] if mask is None else z['ok'] & mask
    sel=ok[z['ok']]
    life=z['L'][sel];raw=z['raw'][ok];d=z['d'][ok];n=len(d)
    assert n>0 and n==len(life)
    r=simulation.summary(life,d,n);delta=d-life
    r.update(opportunities=int(len(ok) if mask is None else mask.sum()),sum_L=life.sum(),sum_d=d.sum(),
             sum_U=np.maximum(-delta,0).sum(),sum_O=np.maximum(delta,0).sum())
    r['censored']=r['opportunities']-n
    for h,values in zip(scoring.HZ,z['errors'][sel].sum(0),strict=True):
        for metric,x in zip(['sq','angle','hit','radial'],values,strict=True):r[f'{metric}_{h}']=x
    return r
def day_data(z,arm,meta):
    a=z['m']['summary'];flights=a['flights'];ok=z['ok']
    day=row(z)
    # Keep the sequential floating-point accumulation in flight.replay (Python sum uses compensation).
    seconds=bits=0.
    for x in flights:
        seconds+=x['duration_s']
        bits+=x['net_mbps']*x['duration_s']*1e6
    day.update(duration=seconds,bits=bits,
               tx=sum(x['transmit_s'] for x in flights),lost=sum(x['transmit_s']*(x['tx_unlock_pct'] or 0.)/100 for x in flights),
               errtime=sum(x['transmit_s']*(x['mean_tx_bler'] or 0.) for x in flights),flights=len(flights))
    if arm in oldarms:
        for k in ['effective','issued','eligible','events','zero','capped','duration','bits','censored','opportunities']:
            assert day[k]==a[k],(meta,k,day[k],a[k])
    signed=z['d'][ok]-z['L']
    if arm in deep or arm=='F':
        raw=z['raw'][ok]
        for j,s in enumerate(GRID):
            h=scoring.score(raw,z['L'],s)
            day['events_g'+str(j)]=h['events'];day['eff_g'+str(j)]=h['effective']
            if s==meta['scale']:assert all(day[k]==x for k,x in h.items())
    r=dict(meta,**day)
    return r,signed[signed>1e-8]
def curves(z):
    w=b5.weights(len(z))
    def col(k):return z[k].to_numpy(float)
    def calc(k,d='eligible',mul=1.):return mul*((w@col(k))/(w@col(d)))
    c=b5.curves(z)
    c.update(mean_L=calc('sum_L'),mean_d=calc('sum_d'),U=calc('sum_U'),O=calc('sum_O'),zero_pct=calc('zero',mul=100),
             capped_pct=calc('capped',mul=100),duty_pct=calc('tx','duration',100),tx_unlock_pct=calc('lost','tx',100),tx_bler_pct=calc('errtime','tx',100))
    for h in scoring.HZ:
        c.update({f'rmse_{h}':np.sqrt(calc(f'sq_{h}')),f'angle_{h}':calc(f'angle_{h}'),
                  f'hit_pct_{h}':calc(f'hit_{h}',mul=100),f'radial_{h}':calc(f'radial_{h}')})
    for x,y in [('mean_L','U'),('mean_d','O')]:np.testing.assert_allclose(c[x],c[y]+c['effective_s'],rtol=0,atol=2e-13)
    return c
def equal(z,meta,frontier):
    w=b5.weights(len(z));n=w@z.eligible.to_numpy(float)
    r,t=[(w@z[[f'{k}{j}' for j in range(len(GRID))]].to_numpy(float))/n[:,None] for k in ['events_g','eff_g']]
    hull=analyze.hull(r,t)
    chosen=hull[3][0,hull[2][0]]
    for j,s in enumerate(GRID):frontier.append(dict(meta,scale=s,R_pct=100*r[0,j],T=t[0,j],non_dominated=int(j in chosen)))
    return {pct:analyze.interpolation(hull,pct/100.) for pct in analyze.RISK}
def compare(stats,ref,meta,check):
    diff={k:abs(float(stats[k])-float(ref[k])) for k in ['estimate','low','high','upper','uncertain']}
    assert max(diff.values())<1e-10,(meta,diff)
    check.append(dict(meta,**diff))
def main(preview=False):
    base.init()
    cells=[x for x in v.rows(OLD/'cells.csv') if x['block']=='B5_FLIGHT']
    archived={(x['cell'],x['metric']):x for x in cells}
    ctr={(x['reference'],x['other'],x['metric']):x for x in v.rows(OLD/'exploratory.csv') if x['block']=='B5_FLIGHT'}
    assert len(archived)==216 and len(ctr)==180
    lookup={(r['panel'],r['bank'],float(r['cadence']),r['arm'],r['day']):k for k,r in base.REF.items()}
    assert len(lookup)==900
    arms=(['F'] if preview else oldarms)+deep
    summary=[];stats=[];paired_out=[];byday=[];lap_data=[];hist=[];leave=[];proof=[];front=[];targets=[]
    unique_new={};unique_days={};units=[];day_contrast=[]
    for g in DAYS:
        for cad in [3.4,6.7]:
            if preview and not all(dest(j).exists() for j in jobs('C7-81') if j[1]==g and j[-1]==cad):continue
            nn={(arm,day):neural(arm,g,day,cad) for arm in deep for day in DAYS[g]}
            for bank in banks[g]:
                print(v.now(),g,cad,bank,flush=True)
                info=dict(panel=g,bank=bank,cadence=cad)
                vals={};ids={};match={};daysets={}
                ref={d:old(lookup[g,bank,cad,'F',d]) for d in DAYS[g]}
                for arm in arms:
                    dat=[];oo=[];lp=[];noi=0
                    for day in DAYS[g]:
                        if arm in deep:
                            z=nn[arm,day];sc=LOCK['scales'][arm]
                            cell=f"D81-{g}-{int(cad*10)}-{arm}"
                        else:
                            key=lookup[g,bank,cad,arm,day]
                            z=ref[day] if arm=='F' else old(key)
                            sc=z['m']['task']['factor'];cell=base.REF[key]['cell']
                        ids[arm]=cell
                        a=z['m']['summary'];ms=1000*a['delay_s'];ok=z['ok']
                        validation(g,bank,cad,day,arm,z,ref[day])
                        m=dict(info,arm=arm,cell=cell,mode='TRACE_BOTH',scale=sc,delay_ms=ms,model_bank=('FROZEN' if arm in deep else bank))
                        d,o=day_data(z,arm,dict(m,day=day))
                        dat.append(d);oo.append(o)
                        if arm in deep:
                            unique_days[cell,day]=dict(d,bank='FROZEN')
                        if arm=='F':
                            noi+=int((z['donors']>0).sum())
                            if cad==6.7:assert not np.any(z['donors'])
                        for j in np.unique(z['lap']):
                            lp.append(dict(lap=j,day=day,**row(z,z['lap']==j)))
                        if arm=='F' or (arm in deep and bank==banks[g][0]):
                            for f in a['flights']:
                                u=f['unit'];mask=z['units']==u
                                obs,truth=a['input_signatures'][u]
                                p=dict(m,bank=m['model_bank'],day=day,unit=u,obs_sha=obs,truth_sha=truth,
                                       donors=len(f['donor_units']) if arm=='F' else '',duration_s=f['duration_s'],link_Mbps=f['net_mbps'],
                                       **row(z,mask))
                                units.append(p)
                        if arm in deep:
                            proof.append(dict(info,arm=arm,day=day,n_flights=len(a['flights']),observations=len(ok),eligible=ok.sum(),
                                     input_digest=v.digest(a['input_signatures']),same_observations=1,same_scores_mask=1,same_time_lap=1,same_ground_truth=1))
                    df=pd.DataFrame(dat);byday.extend(dat)
                    assert df.day.tolist()==sorted(DAYS[g])
                    assert df.eligible.sum()==counts[g,cad]
                    daysets[arm]=df
                    c=curves(df);vals[arm]=c
                    extra=np.concatenate(oo)
                    assert len(extra)==df.events.sum()
                    rec=dict(m,days=len(df),flights=df.flights.sum(),opportunities=df.opportunities.sum(),censored=df.censored.sum(),
                             n=df.eligible.sum(),events=df.events.sum(),duration=df.duration.sum(),zero=df.zero.sum(),capped=df.capped.sum(),
                             positive_donors=noi if arm=='F' else '',p95_positive_O=np.quantile(extra,.95) if extra.size else '',
                             **{k:y[0] for k,y in c.items()})
                    for metric,x in c.items():
                        st=b5.stats(x)
                        stats.append(dict(m,days=len(df),n=df.eligible.sum(),metric=metric,**st))
                        if metric=='risk_pp':
                            rec['upper95_pct']=st['upper'] if not st['uncertain'] else ''
                            rec['uncertain']=st['uncertain']
                        if metric in ['risk_pp','effective_s','link_Mbps']:
                            if arm in oldarms:
                                compare(st,archived[cell,metric],dict(kind='absolute',cell=cell,other='',metric=metric),hist)
                            else:
                                nr=dict(cell=cell,block='B5_FLIGHT',panel=g,arm=arm,mode='TRACE_BOTH',bank='FROZEN',budget='LOG',cadence=cad,aperture='32x32',
                                        scale_key=f'run03.{arm}',scale=sc,n=len(df),qualified='transfer',metric=metric,**st)
                                if (cell,metric) in unique_new:assert nr==unique_new[cell,metric]
                                unique_new[cell,metric]=nr
                    summary.append(rec)
                    if arm in deep or arm=='F':
                        match[arm]=equal(df,m,front)
                    for gone in df.day:
                        cut=df[df.day!=gone]
                        leave.append(dict(m,removed_day=gone,risk_pp=100*cut.events.sum()/cut.issued.sum(),effective_s=cut.effective.sum()/cut.eligible.sum(),
                                      link_Mbps=cut.bits.sum()/cut.duration.sum()/1e6,rmse_3=np.sqrt(cut.sq_3.sum()/cut.eligible.sum()),hit_pct_3=100*cut.hit_3.sum()/cut.eligible.sum()))
                    for lap,y in pd.DataFrame(lp).groupby('lap'):
                        n=y.eligible.sum()
                        lap_data.append(dict(m,lap=lap,n=n,events=y.events.sum(),risk_pp=100*y.events.sum()/n,effective_s=y.effective.sum()/n,
                                             mean_L=y.sum_L.sum()/n,mean_d=y.sum_d.sum()/n,rmse_3=np.sqrt(y.sq_3.sum()/n),angle_3=y.angle_3.sum()/n,hit_pct_3=100*y.hit_3.sum()/n))
                for arm in arms[1:]:
                    dm=dict(info,left='F',right=arm,reference=ids['F'],other=ids[arm],days=len(DAYS[g]))
                    for metric,x in vals['F'].items():
                        y=vals[arm][metric]
                        st=b5.stats(x-y,metric=='risk_pp' and (np.ptp(x)<1e-14 or np.ptp(y)<1e-14))
                        paired_out.append(dict(dm,metric=metric,**st))
                        if metric in ['risk_pp','effective_s','link_Mbps'] and arm in oldarms:
                            compare(st,ctr[ids['F'],ids[arm],metric],dict(kind='paired',cell=ids['F'],other=ids[arm],metric=metric),hist)
                    for x,y in zip(daysets['F'].itertuples(),daysets[arm].itertuples(),strict=True):
                        assert x.day==y.day and x.eligible==y.eligible
                        day_contrast.append(dict(dm,day=x.day,dT=(x.effective-y.effective)/x.eligible,dR_pp=100*(x.events-y.events)/x.eligible,
                                             dG=(x.bits-y.bits)/x.duration/1e6,dRMSE3=np.sqrt(x.sq_3/x.eligible)-np.sqrt(y.sq_3/y.eligible),
                                             dHit3_pp=100*(x.hit_3-y.hit_3)/x.eligible))
                    if arm in deep:
                        for target in analyze.RISK:
                            x=match['F'][target];y=match[arm][target];delta=x-y
                            valid=delta[1:][np.isfinite(delta[1:])];pct=len(valid)/100.
                            lo,hi=paired.ci(delta[0],valid) if np.isfinite(delta[0]) and pct>=95 else (np.nan,np.nan)
                            status='CI' if np.isfinite(lo) else ('outside support' if not np.isfinite(delta[0]) else 'exploratory' if pct<95 else 'degenerate')
                            def clean(x):return x if np.isfinite(x) else ''
                            targets.append(dict(dm,target_pct=target,left_T=clean(x[0]),right_T=clean(y[0]),estimate_s=clean(delta[0]),lo95=clean(lo),hi95=clean(hi),valid_pct=pct,status=status))
    if preview:
        export('preview',summary);export('preview_pairs',paired_out);export('preview_equal',targets);return
    assert len(proof)==300 and len(summary)==96 and len(hist)==396 and len(unique_new)==24 and len(unique_days)==100
    assert len(byday)==1200 and len(units)==199*2*5
    for name,items in [('summary_8',summary),('intervals',stats),('paired_F_minus_other',paired_out),('by_day_views',byday),
                      ('by_day_unique',[x for x in byday if x['arm'] in oldarms]+list(unique_days.values())),('lap',lap_data),('old_stats_regression',hist),
                      ('leave_day',leave),('paired_days',day_contrast),('matched_inputs',proof),('hold_frontier',front),('equal_risk',targets),
                      ('cells_B5_append',unique_new.values()),('cells_B5_merged',cells+list(unique_new.values())),('per_flight_3',units)]:export(name,items)
    assert v.rows(R/'cells_B5_merged.csv')[:216]==cells
    print('All regressions passed',flush=True)
if __name__=='__main__':main('preview' in sys.argv)
