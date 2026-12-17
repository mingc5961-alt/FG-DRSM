"""Build seed-level tables exclusively from independent readings of final TEST receipts."""
from test_matrix import *
from collections import defaultdict
def extract(lock,ver,subset=None):
    completed=read(L/'test_complete.json')
    assert completed['version']==ver and completed['n']==(19584 if subset is None else len(subset)) and completed['index']==sha(R/'test_index.csv')
    areas=defaultdict(list);p95=defaultdict(list)
    uav_path=N/'edf_by_uav.csv'
    with uav_path.with_suffix('.partial').open('w',newline='') as sink:
        writer=None
        for i,job in enumerate(plan(lock,ver) if subset is None else subset,1):
            rec=receipt(job,False)
            o=json.loads(zstandard.ZstdDecompressor().decompress(dest(job).read_bytes()))
            assert o['receipt_sha']==sha(location(job)[0]) and o['job']==job and o['audit_sha']==sha(P/'audit.py')
            assert o['audit_digest']==digest({k:x for k,x in o.items() if k!='audit_digest'})
            a=rec['summary'];arm=job['arm'];panel=job['panel'];clock=job['clock']
            tag={k:job[k] for k in ('panel','seed','arm','mode','clock','scale')}
            tag.update(delay_ms=job['seconds']*1000,**lock['qualified'][arm])
            def holding(row,tag,kind):
                z=row['hold'].copy()
                p95[tag['panel'],tag['arm'],clock].extend(z.pop('positive_O'))
                line=dict(tag,**z)
                if kind=='OPEN':
                    areas['hold_by_seed'].append(line)
                    curve=row['curve']
                    for scale,events,total in zip(GRID,curve['events'],curve['effective'],strict=True):
                        areas['frontier_by_seed'].append(dict(panel=panel,seed=job['seed'],arm=tag['arm'],scale=scale,
                                                             events=events,n=803,effective=total,R=events/803,T=total/803))
                return line
            row=holding(o,tag,job['mode'])
            if job['mode']=='OPEN':
                if arm=='F' and subset is None:
                    alt=dict(tag,arm='F-Phys432',scale=1.,tune_ok=None,check_ok=None,risk_ok=None)
                    holding(o['F432'],alt,'OPEN')
                for idx,horizon in enumerate(HZ):
                    s,ang,hit,rad=o['errors'][idx]
                    areas['center_by_seed'].append(dict(tag,horizon=horizon,n=803,sse=s,rmse=math.sqrt(s/803),angle=ang/803,
                                                hit_pct=100*hit/803,radial=rad/803,hit_n=int(hit)))
                for group,z in o['strata'].items():
                    if panel=='R16' and group in ('repeat','aperiodic'):continue
                    for idx,horizon in enumerate(HZ):
                        s,ang,hit,rad=z['sums'][idx]
                        areas['strata_by_seed'].append(dict(arm=arm,seed=job['seed'],panel=panel,stratum=group,horizon=horizon,
                            n=z['count'],sse=s,angle_sum=ang,hit_n=hit,radial_sum=rad))
            else:
                ledger=o['ledger'];users=o['users']
                gaps=[gap for u in users for gap in u['gaps']]
                for user in users:
                    stat=user.copy();dt=stat.pop('gaps')
                    stat.update(mbps=stat['bits']/180e6,p95_gap=np.percentile(dt,95) if dt else None)
                    line=dict(tag,**stat)
                    if writer is None:
                        writer=csv.DictWriter(sink,fieldnames=list(dict.fromkeys([*line,'mean_gap_s','inside_failed','outside_success'])))
                        writer.writeheader()
                    writer.writerow(line)
                permitted=sum(u['permitted_s'] for u in users)
                available=180-ledger['sensing_s']-ledger['switch_s']-ledger['recovery_data_s']
                areas['edf_by_seed'].append(dict(row,**ledger,min_user=a['min_user'],available_s=available,permitted_s=permitted,
                    bad_fraction=ledger['bad_s']/ledger['active_s'] if ledger['active_s']>0 else None,
                    serving_fraction=permitted/available if available>0 else None,mean_gap=np.mean(gaps),p95_gap=np.percentile(gaps,95),
                    max_gap=max(gaps),fixes_min=min(u['fixes'] for u in users),fixes_max=max(u['fixes'] for u in users),
                    over_next_start=a['over_next_start'],overlap=a['overlap']))
            if i%1024==0:print(v.now(),'aggregate',i,flush=True)
    uav_path.with_suffix('.partial').replace(uav_path)
    for k,items in areas.items():
        if k in ('hold_by_seed','edf_by_seed'):
            for x in items:x['R_pct']=100*x['R']
        table(N/(k+'.csv'),items)
    assert len(areas['edf_by_seed'])==(13824 if subset is None else len(subset)//2) and len(areas['center_by_seed'])==(5760 if subset is None else len(subset)//2)*6
    table(R/'positive_o.csv',[dict(panel=g,arm=a,clock=c,n=len(z),p95_positive_O=np.quantile(z,.95) if z else None)
                              for (g,a,c),z in p95.items()])
if __name__=='__main__':extract(*locked())
