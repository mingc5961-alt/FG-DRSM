from common_patch import *
from open_patch import with_cohort,cluster
from fixed_replay import jobs,data_and_bank
from real_link import METHODS,traces,Service,shadow_field,measure
from engine import angles,array_gain
from slot_queue import queue_ledger
from aggregate_results import contrasts
import csv

def schedule(lo,hi,cut,q):
    # User 0 owns the first quantum in every sixteen, phase zero at segment start.
    period=16*q
    starts=lo+np.arange(int(np.ceil((hi-lo)/period)))*period
    edges=np.unique(np.clip(np.r_[cut,starts,starts+q],lo,hi))
    a,b=edges[:-1],edges[1:];mid=(a+b)*.5
    cell=np.searchsorted(cut,mid,side='right')-1
    return a,b-a,cell,np.remainder(mid-lo,period)<q

def ledgers(unit,parts,plans):
    radio=p.closed.Radio(parts[0][2].cfg);radio.threshold-=5.
    # Per segment the same capped offered load is carried forward over covered flight time.
    states=[dict(bits=0.,reference=0.,full=0.,duration=0.,air=0.,bad=0.,active=0.,active_bad=0.,backlog=0.) for _ in range(2)]
    for j,((lo,hi,w),issued) in enumerate(zip(parts,plans)):
        end=np.array([v.end for v in issued]);centers=np.stack([v.center for v in issued]);horizon=end+np.array([v.hold for v in issued])
        cut=np.unique(np.clip(np.r_[lo,hi,lo+.02*np.arange(int(np.ceil((hi-lo)/.02))),end,end-p.closed.COST,horizon],lo,hi))
        a,b=cut[:-1],cut[1:];dt=b-a;mid=(a+b)/2
        ids=np.searchsorted(end,mid,side='right')-1;next_id=np.minimum(ids+1,len(end)-1)
        sensing=(mid>=end[next_id]-p.closed.COST)&(mid<end[next_id]);valid=(ids>=0)&(mid<horizon[ids])&~sensing
        rate=np.zeros(len(mid));bad=np.zeros(len(mid),bool);ts=mid[valid];i=ids[valid]
        if len(ts):
            h=np.clip((ts-end[i])*2,0,20);k=h.astype(int)
            pred=centers[i,k]+(h-k)[:,None]*(centers[i,np.minimum(20,k+1)]-centers[i,k]);aim=angles(pred)
            xyz=np.column_stack([np.interp(ts,w.times,v) for v in w.positions[0].T]) if hasattr(w,'positions') else w.truth(0,ts)[0]
            sh=shadow_field(unit,j,w,int(np.ceil((hi-lo)/.02))+2);sh=np.interp((ts-lo)/.02,np.arange(len(sh)),sh)
            mcs=np.searchsorted(radio.threshold,radio.snr(pred,aim,(32,32)),side='right').clip(1,len(radio.se))-1
            rate[valid]=radio.goodput(radio.snr(xyz,aim,(32,32),sh),mcs)[0]
            bad[valid]=10*np.log10(1024/array_gain(aim,angles(xyz),(32,32)))>3
        for state,(start,length,cell,slot) in zip(states,[(a,dt,np.arange(len(dt)),np.ones(len(dt),bool)),schedule(lo,hi,cut,w.cfg['simulation']['tdma_quantum_s'])]):
            use=valid[cell]&slot;loss=bad[cell]&use
            cap=rate[cell]*np.where(use,length,0.)
            bits,ref,active,missed=queue_ledger(cap,40.625e6*(start-lo)+state['backlog'],np.where(use,length,0.),loss)
            state['bits']+=bits;state['reference']+=ref;state['full']+=cap.sum();state['duration']+=hi-lo
            state['air']+=length[use].sum();state['bad']+=length[loss].sum()
            state['active']+=active;state['active_bad']+=missed;state['backlog']+=40.625e6*(hi-lo)-bits
    return [dict(delivered_bits=s['bits'],queue_error_bits=abs(s['reference']-s['bits']),active_tx_s=s['active'],permitted_s=s['air'],duration_s=s['duration'],full_buffer_goodput_mbps=s['full']/s['duration']/1e6,load_40p625_mbps=s['bits']/s['duration']/1e6,effective_duty_pct=100*s['air']/s['duration'],permitted_window_unlock_pct=100*s['bad']/s['air'] if s['air'] else None,active_tx_unlock_pct=100*s['active_bad']/s['active'] if s['active'] else None) for s in states]

def l7plans(scene,unit,cadence,obs):
    from foundation_cpu import issue
    f=CACHE/'l7_cpu'/scene/unit/f'{cadence}.npz'
    if not f.exists():
        groups=issue(obs)
        items=[r for seq in groups for r in seq]
        f.parent.mkdir(parents=True,exist_ok=True)
        p.write_npz(f,plan=np.stack([r.center for r in items]),hold=[r.hold for r in items],time=[r.end for r in items])
        return groups
    with np.load(f) as z:
        t=z['time'];np.testing.assert_array_equal(t,[o.t for seq in obs for o in seq])
        items=[p.closed.Purchase(e,c,h,'L7') for e,c,h in zip(t,z['plan'],z['hold'])]
    idx=0;groups=[]
    for seq in obs:
        groups.append(items[idx:idx+len(seq)]);idx+=len(seq)
    return groups

def unit_job(spec):
    scene,unit,mode,cadence=spec
    fn=CACHE/'real_v2'/scene/unit/mode/f'{cadence}.json'
    if fn.exists():return json.loads(fn.read_bytes())
    data_and_bank(scene,unit,mode)
    parts,times,obs=traces(scene,unit,cadence)
    folder=HERE/'wireless_real'/scene/unit
    rows=[]
    with (folder/mode/f'{cadence}.csv').open() as f:
        old={row['method']:row for row in csv.DictReader(f)}
    old['L7']=json.loads((folder/'L7'/f'{cadence}.json').read_bytes())
    for method in (*METHODS,'L7'):
        if method=='L7':plans=l7plans(scene,unit,cadence,obs)
        else:
            svc=Service(method);plans=[[svc.buy(0,o) for o in seq] for seq in obs]
        unshared,shared=ledgers(unit,parts,plans)
        original=measure(unit,parts,times,plans)
        archive=old[method];un=unshared
        err=abs(un['load_40p625_mbps']-original['net_mbps'])*un['duration_s']*1e6
        def delta(a,b):
            if a is None and (b is None or b==''):return 0.
            if a is None or b is None or b=='':return float('inf')
            return abs(a-float(b))
        uerr=delta(un['permitted_window_unlock_pct'],original['tx_unlock_pct'])
        if max(err,uerr,shared['queue_error_bits'])>1e-9:raise AssertionError((spec,method,err,uerr))
        archive_bits=abs(un['load_40p625_mbps']-float(archive['net_mbps']))*un['duration_s']*1e6
        archive_unlock=delta(un['permitted_window_unlock_pct'],archive['tx_unlock_pct'])
        air_err=abs(un['permitted_s']-float(archive['transmit_s']))
        bler_err=delta(original['mean_tx_bler'],archive['mean_tx_bler'])
        if method!='L7' and max(archive_bits,archive_unlock)>1e-9:raise AssertionError((spec,method,archive_bits,archive_unlock))
        for name,out in [('unshared',un),('shared_1of16',shared)]:
            rows.append(dict(scene=scene,unit=unit,cluster=cluster(scene,unit),protocol=mode,cadence_s=cadence,method=method,ledger=name,**out,archive_unshared_error_bits=archive_bits,archive_unshared_unlock_error_pp=archive_unlock,archive_unshared_air_error_s=air_err,archive_unshared_bler_error=bler_err,replay_error_bits=err,plan_source='CPU_bf16_reconstruction' if method=='L7' else 'frozen_deterministic_service'))
    fn.parent.mkdir(exist_ok=True,parents=True);p.jsonwrite(fn,rows);return rows

def unit_group(key):
    scene,unit,cadence=key
    modes=('past_days_only','past_days_other_uav') if scene=='AMOVFLY' else ('past_days_only',)
    return [r for mode in modes for r in unit_job((scene,unit,mode,cadence))]

def run():
    units=sorted({(s,u,cad) for s,u,mode in jobs() if s in ('AMOVFLY','IDF_DS') for cad in (3.4,6.7)})
    tab=p.pd.DataFrame([r for v in pool_map(unit_group,units) for r in v])
    p.csvwrite(ROOT/'real_link_dual_denominator_units.csv.gz',tab)
    data=with_cohort(tab[tab.ledger=='shared_1of16'])
    metrics=['full_buffer_goodput_mbps','load_40p625_mbps','effective_duty_pct','permitted_window_unlock_pct','active_tx_unlock_pct']
    out=contrasts(data,['scene','protocol','cadence_s'],metrics,'L0',serial=True)
    out['plan_source']=np.where(out.method=='L7','CPU_bf16_reconstruction','frozen_deterministic_service')
    p.csvwrite(ROOT/'real_link_shared_slot.csv',out)
    figure(out)

def figure(out):
    os.environ['MPLCONFIGDIR']=str(CACHE/'mpl')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    keys=list(out.groupby(['scene','protocol']).groups)
    fig,axs=plt.subplots(2,len(keys),figsize=(3.65*len(keys),7.4),sharey='row',layout='constrained')
    for col,(scene,mode) in enumerate(keys):
        for row,cadence in enumerate((3.4,6.7)):
            ax=axs[row,col]
            sub=out[(out.scene==scene)&(out.protocol==mode)&(out.cadence_s==cadence)]
            methods=list(METHODS)+['L7']
            y=np.arange(len(methods))
            for metric,offset,marker,color,label in [
                    ('full_buffer_goodput_mbps',-.16,'o','#246099','Full buffer'),
                    ('load_40p625_mbps',.16,'s','#a64320','40.625 Mbps offered')]:
                d=sub[sub.metric==metric].set_index('method').loc[methods]
                error=np.maximum(0,np.vstack([d['mean']-d.lo95,d.hi95-d['mean']]))
                ax.errorbar(d['mean'],y+offset,xerr=error,fmt=marker,color=color,ms=3,capsize=2,lw=.9,label=label)
            ax.set_yticks(y,labels=[m.replace('_',' ') if m!='L7' else 'L7 (CPU BF16)' for m in methods])
            ax.set_ylim(len(y)-.5,-.5);ax.grid(axis='x',alpha=.25)
            ax.set_title(f'{scene.replace("_"," ")} · {cadence} s\n{mode.replace("_"," ")}',fontsize=9)
            if row==1:ax.set_xlabel('Link goodput (Mbps)')
    handles,labels=axs[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='outside lower center',ncol=2,frameon=False)
    for ext in ('png','pdf'):
        tmp=ROOT/f'real_link_shared_slot.{ext}.tmp'
        fig.savefig(tmp,format=ext,dpi=300);tmp.replace(ROOT/f'real_link_shared_slot.{ext}')
    plt.close(fig)

if __name__=='__main__':run()
