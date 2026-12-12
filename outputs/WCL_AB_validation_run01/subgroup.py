"""Offline summaries of archived events. Called only after completion gate."""
from binding import *
from collections import defaultdict
import gzip
def audit(data,root):
    def events(r):
        with gzip.open(root/r.cell_id/(r.task_id+'.json.gz'),'rt') as f:return [json.loads(line) for line in f]
    records=[];equal=[]
    ks={(r.panel,r.cluster_key):r for r in data[(data.block=='OPEN')&(data.method=='KS')].itertuples()}
    for r in data[data.block.isin(['OPEN','SOURCE','REAL_OPEN','REAL_SOURCE','DEPLOY'])].itertuples():
        if r.mode!='OPEN' and r.block!='DEPLOY':continue
        ev=events(r)
        if r.block=='SOURCE' and r.center_sources=='EL' and r.head_sources=='NONE' and r.lap_hint=='ON':
            other=events(ks[r.panel,r.cluster_key])
            assert len(other)==len(ev) and all(a['center']==b['center'] and a['t']==b['t'] for a,b in zip(ev,other))
            equal.append(dict(task_id=r.task_id,n=len(ev),equal=sum(x['d']==y['d'] for x,y in zip(ev,other))))
        sums=defaultdict(lambda:np.zeros(7))
        for e in ev:
            if 'L' not in e:continue
            src=e.get('source','NA')
            labels=['source_'+str(src)]
            if 'lap' in e:labels.append('segment_'+str(e['lap']))
            if 'fallback' in e:labels+=['fallback' if e['fallback'] else 'quantile']
            if e.get('span') is not None:labels+=['span_le_10' if e['span']<=10 else 'span_gt_10']
            if 'uid' in e and r.panel=='M8':
                seed=int(r.seed)
                info=assignment(seed)
                labels+=['random' if info[e['uid']]['motion_type']==5 else 'regular']
            for label in labels:
                sums[label]+=[1,int(e['d']>e['L']+1e-8),min(e['d'],e['L']),e.get('ne',0),e.get('minimum',False),e.get('donors',0),e.get('capped',0)]
        for label,v in sums.items():
            records.append(dict(task_id=r.task_id,cell_id=r.cell_id,cluster=r.cluster_key,subgroup=label,n=v[0],events=v[1],effective=v[2],
                                mean_ess=v[3]/v[0],minimum_share=v[4]/v[0],mean_donors=v[5]/v[0],candidate_caps=v[6]))
    pd.DataFrame(records).to_csv(D/'subgroups.csv.gz',index=False)
    pd.DataFrame(equal).to_csv(D/'ks_vs_masked.csv',index=False)
from functools import lru_cache
@lru_cache(192)
def assignment(seed):return engine.assign(seed,engine.block_index(seed),'mixed_balanced')
