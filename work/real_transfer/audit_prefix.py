"""Recompute earlier predictions using inputs physically cut at the query time."""
import json
import numpy as np
from centers_real import predict
from flights_real import HERE, load_flight, windows
from run_transfer import source, geometric_inputs, local_features, ext_features, compare

if __name__=='__main__':
    win=windows()[0]
    _,paid,_=load_flight(win)
    records=[]
    with np.load(HERE/'events'/f"{win['flight_id']}.npz") as old:
        for end in (16,32):
            early=paid[:end]
            p=predict(early,threads=2,batch=16)
            for b in ('raw','tuned'):
                diffs=[]
                for arm,suffix in [('native','0'),('local','_L'),('external','_E'),('full','_FULL')]:
                    new=p[b+suffix]
                    ref=old[f'{b}_{arm}_center'][:end]
                    diffs.append(np.max(np.abs(new-ref)))
                assert max(diffs)<1.e-3,(end,b,diffs)
                c=p[b+'_FULL']
                g=geometric_inputs(early,c,p[b+'_tube'])
                e=ext_features.extract(c,p['library'],np.arange(end))
                l=local_features.extract(early,c,np.arange(end))
                np.testing.assert_array_equal(e[:,0],old[b+'_full_has_e'][:end])
                np.testing.assert_array_equal(l[:,0],old[b+'_full_has_l'][:end])
                tr,_=source(b)
                q,_=compare.predict(tr,dict(g=g,e=e,l=l))
                max_q=max(abs(data-old[f'{b}_full_q_{arm}'][:end]).max() for arm,data in q.items())
                assert max_q<1.e-8,(end,b,max_q)
                records.append(dict(flight=win['flight_id'],paid_prefix_len=end,backbone=b,
                                    max_center_abs_difference_m=max(diffs),
                                    max_life_q_abs_difference_s=max_q,
                                    paid_old_revisit_support=int((l[:,0]>0).sum())))
    folder=HERE/'audit'
    folder.mkdir(exist_ok=True)
    (folder/'causal_cutoff.json').write_text(json.dumps(records,indent=2),encoding='utf8')
    print(records)
