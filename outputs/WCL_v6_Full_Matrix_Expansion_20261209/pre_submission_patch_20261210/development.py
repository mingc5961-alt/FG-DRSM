from common_patch import *
from revised_closed_loop import simulate

def job(case):
    scene,seed,arm,scale=case
    assert seed in PROTOCOL['development_seeds']
    return cached('development',case,lambda:simulate(scene,seed,849,arm,PROTOCOL['alpha'],scale))

def main():
    q=PROTOCOL
    rows=pool_map(job,[(scene,seed,arm,scale) for scale in q['scale'] for arm in q['arms'] for seed in q['development_seeds'] for scene in q['scenes']])
    tab=p.pd.DataFrame(rows)
    candidates=[];selected={}
    for name,spec in q['deployments'].items():
        selected[name]={}
        for arm in q['arms']:
            data=tab[(tab.method==arm)&tab.scene.isin(spec['scenes'])]
            means=data.groupby('scale',as_index=False).agg(risk_pct=('risk_pct','mean'),net_mbps=('load_650_mbps','mean'),n=('seed','size'))
            assert len(means)==12 and (means.n==4*len(spec['scenes'])).all()
            feasible=means[means.risk_pct<=spec['cap_pct']]
            best=(feasible.sort_values(['net_mbps','risk_pct','scale'],ascending=[False,False,True]) if len(feasible) else means.sort_values(['risk_pct','net_mbps','scale'],ascending=[True,False,True])).iloc[0]
            selected[name][arm]=dict(alpha=q['alpha'],scale=float(best.scale),risk_pct=float(best.risk_pct),net_mbps=float(best.net_mbps),fallback=feasible.empty)
            candidates.extend(dict(deployment=name,arm=arm,**r) for r in means.to_dict('records'))
    p.jsonwrite(ROOT/'dev_selection_audit.json',dict(protocol_sha256=hashlib.sha256((ROOT/'protocol.json').read_bytes()).hexdigest(),protocol=q,world_trials=rows,candidates=candidates,selected=selected))
if __name__=='__main__':main()
