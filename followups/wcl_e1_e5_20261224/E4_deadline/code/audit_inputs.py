"""Independently join the archived grids and frozen evaluation tables to signed source files."""
import sys,os,hashlib
from pathlib import Path
import pandas as pd,numpy as np
from e5base import read,sha,receipt,grid
cfg=read('config/design.json')
groups={'first':['F','CQR','SE','SL'],'K':['K']}
def verify(group,stage):
    if stage=='TUNE':
        name=f'results/{group}_grid.csv'
        assert sha(name)==read(f'config/{group}-TUNE.json')['grid_sha']
        z=pd.read_csv(name)
        rows=None
    else:
        name=f'results/{group}_{stage}_seeds.csv.gz'
        assert sha(name)==read(f'config/{group}-{stage}.json')['seeds_sha']
        d=pd.read_csv(name)
        assert set(d.split)=={stage} and set(d['mode'])=={'OPEN'}
        indexed=d.set_index(['arm','budget','panel','seed','alpha'])
        assert indexed.index.is_unique
        rows=indexed.to_dict('index')
    counts=[]
    start,n=cfg['seeds'][stage]
    for a in groups[group]:
        for b in cfg['budgets']:
            if stage=='TUNE':
                ks=grid
            else:
                ks=sorted(set(d[(d.arm==a)&(d.budget==b)].alpha))
            source_count={'E4':0,'E5':0,'replay':0}
            if ks:
                digest=hashlib.sha256()
                for g in ['M8','R16']:
                    total={k:[0,0,0.] for k in ks}
                    for seed in range(start,start+n):
                        prefix=f'{g}-{seed}-{b}-OPEN'
                        folder='open' if stage=='TUNE' else stage
                        if b in [433,849]:
                            path=Path(os.environ['E5'])/'cache'/folder/(prefix+'-all.json')
                            lab='E5'
                        else:
                            path=Path(os.environ['E4'])/'cache'/a/folder/(prefix+'.json')
                            lab='E4'
                        source={r['alpha']:r for r in receipt(path) if r['arm']==a}
                        digest.update(bytes.fromhex(sha(path)))
                        extra={}
                        if not set(ks)<=set(source):
                            ext=Path('cache')/stage/(prefix+'-'+a+'.json')
                            extra={r['alpha']:r for r in receipt(ext)}
                            digest.update(bytes.fromhex(sha(ext)))
                            for k,p in source.items():
                                assert all(abs(extra[k][col]-p[col])<1e-7 for col in ['N','events','T','D','L','O','U','zero'])
                        for k in ks:
                            label=lab if k in source else 'replay'
                            record=source[k] if k in source else extra[k]
                            assert (record['split'],record['mode'],record['arm'],record['budget'],record['panel'],record['seed'],record['alpha'])==(stage,'OPEN',a,b,g,seed,k)
                            assert record['N']==cfg['slots'][str(b)]['n'] and record['delay_ms']==0
                            source_count[label]+=1
                            if rows is None:
                                v=total[k]
                                v[0]+=record['N'];v[1]+=record['events'];v[2]+=record['T']
                            else:
                                expected=rows.pop((a,b,g,seed,k))
                                assert expected['source']==label
                                for col in ('N','events','T','L','O','U','D','zero'):
                                    assert abs(record[col]-expected[col])<1e-7
                    if rows is None:
                        tab=z[(z.arm==a)&(z.budget==b)&(z.panel==g)].set_index('alpha')
                        assert len(tab)==len(ks)
                        for k,(den,events,t) in total.items():
                            assert tab.at[k,'N']==den and tab.at[k,'events']==events
                            assert abs(tab.at[k,'T_s']-t/den)<1e-9 and abs(tab.at[k,'R_pct']-100*events/den)<1e-9
            assert sum(source_count.values())==len(ks)*n*2
            counts.append(dict(split=stage,arm=a,budget=b,unique_scales=len(ks),seed_pairs=n,
                               **source_count,receipts_digest=digest.hexdigest() if ks else ''))
    if rows is not None:assert not rows
    return counts
if __name__=='__main__':
    data=[]
    for group in groups:
        for stage in ['TUNE','CHECK','TEST']:
            if '--partial' in sys.argv and group=='K' and stage=='TEST':continue
            data+=verify(group,stage)
    q=pd.DataFrame(data)
    print(q.groupby('split')[['E4','E5','replay']].sum())
    if '--partial' not in sys.argv:
        assert len(q)==135
        q.to_csv('results/final_sources.csv',index=False)
