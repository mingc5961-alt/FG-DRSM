from evaluate import *
import flight,stats
flightpath=O.parents[2]/'new/flight_d81/results/per_flight_3.csv'
banks=dict(AMOV='PAST_OTHER_UAV',IDF='SIM_BANK')
def work(j):
    panel,day,slot,cad=j
    bank=banks[panel]
    f=cache/'flight'/f'{panel}-{day}-{cad}.json'
    def task():
        c=dict(panel=panel,arm='F',mode='TRACE_BOTH',budget='FIXED',aperture='32x32',bank=bank,block='B5_FLIGHT',cadence=cad)
        r=v.config(c,C)
        r.update(geom='F',mode='OPEN',methods=('F','SEL','NOE'),seed=-1,qs={},diagnostics=True)
        a,e,_=flight.replay(r,slot,.8)
        assert a['day']==day and len(e)==a['opportunities']
        by=defaultdict(list);out=[]
        for z in e:
            if 'L' in z:by[z['unit']].append(z)
        assert len(by)==len(a['flights'])
        for unit,seq in by.items():
            ref=archive[panel,bank,cad,day,unit]
            assert len(seq)==int(ref['eligible'])
            L=np.array([x['L'] for x in seq]);h=quant(np.array([x['raws']['F'] for x in seq]),.8)
            assert len(set((r['lap'],r['t']) for r in seq))==len(seq)
            assert abs(L.sum()-float(ref['sum_L']))<1e-6
            for arm in r['methods']:
                d=quant(np.array([x['raws'][arm] for x in seq]),.8)
                y=sums(L,d)
                if arm=='F':
                    assert np.array_equal(h,[x['d'] for x in seq])
                    assert y['events']==int(ref['events']) and abs(y['T']-float(ref['effective']))<1e-6 and abs(y['D']-float(ref['sum_d']))<1e-6
                out.append(dict(panel=panel,bank=bank,cadence=cad,day=day,unit=unit,arm=arm,center=digest([x['center'] for x in seq]),prefix=digest([x['prefix'] for x in seq]),life=digest(L.tolist()),**y))
        return out
    return snapshot(f,digest([sig(),j,sha(Path(__file__)),sha(flightpath)]),task)
if __name__=='__main__':
    init()
    archive={(r['panel'],r['bank'],r['cadence'],r['day'],r['unit']):r for r in v.rows(flightpath) if r['arm']=='F' and r['bank']==banks[r['panel']]}
    assert len(archive)==398
    jobs=[(g,day,i,c) for g in banks for i,day in enumerate(sorted(flight.panel_days(g)),1) for c in ('3.4','6.7')]
    assert len(jobs)==50
    unit=[r for z in batch('P1_flight',work,jobs,8) for r in z]
    assert len(unit)==1194 and sum(x['N'] for x in unit)==62565
    table(res/'flight_units.csv',unit)
    daily=defaultdict(Counter)
    fields=('panel','bank','cadence','day','arm')
    for r in unit:daily[tuple(r[k] for k in fields)].update({k:r[k] for k in ['N','events','T','D','L','U','O','zero']})
    rr=[dict(zip(fields,key),**values) for key,values in daily.items()]
    assert len(rr)==150
    table(res/'flight_days.csv',rr)
    aa,pp=stats.exploratory(rr,['panel','bank','cadence'],'day')
    table(res/'flight_summary.csv',aa);table(res/'flight_pairs.csv',pp)
    log('P1 199 flights 25 days verified both cadences')
