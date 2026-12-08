"""Reconstruct per-group delivered bits from immutable signed receipts without any new EDF selection."""
from common import *
from module1 import F,world_for
from types import FunctionType
from collections import defaultdict,Counter
import multiprocessing as mp
import time
from traffic import loads
def replay(job):
    s,b=job;name=f'M8-{s}-{b}';dest=F/f'{name}.subgroups.csv'
    if dest.exists():return
    prefix=F/f'{name}.csv'
    while not prefix.exists():time.sleep(4)
    tr=pd.read_csv(prefix.with_suffix('.receipts.csv.gz'),float_precision='round_trip')
    summary=pd.read_csv(prefix).query("group=='all'").set_index('policy')
    world=world_for('M8',s)
    tr=tr[tr.group=='R']
    us=sorted(tr.uid.unique().tolist());assert len(us)==8
    local_loads=FunctionType(loads.__code__,dict(loads.__globals__,range=lambda n:us if n==16 else range(n)))
    class Ledger:pass
    ledgers={p:Ledger() for p in summary.index}
    for e in ledgers.values():e.world=world;e.radio=closed.Radio(world.cfg);e.radio.threshold-=5.;e.records=[]
    # Keep all purchases in the global TDMA ledger, even when the scored UID set is restricted.
    alltr=pd.read_csv(prefix.with_suffix('.receipts.csv.gz'),float_precision='round_trip')
    path_by_key={}
    for u,v in tr.groupby('uid'):
        histories={};last={}
        for r in v.sort_values(['receipt','policy']).itertuples():
            if r.prefix not in histories:
                prev=last.get(r.policy)
                track=histories[prev].fork() if prev is not None else ReceiptTrack()
                o=world.observe(u,float(closed.SLOTS[r.tick]+closed.COST))
                (plan,_),_,_=track.paid(o,True,False,True)
                assert track.key.hex()==r.prefix and closed.signature(plan)==r.center_hash
                histories[r.prefix]=track;path_by_key[r.prefix]=plan
            prior=last.get(r.policy)
            last[r.policy]=r.prefix
            if prior is not None and prior not in last.values():histories.pop(prior,None)
    rows=[]
    for p,v in alltr.groupby('policy'):
        e=ledgers[p]
        for r in v.itertuples():
            q=closed.Purchase(r.end,path_by_key.get(r.prefix),r.hold,r.choice)
            e.records.append((r.uid,r.end,q,r.hold))
        R=local_loads(e,s)
        for grp in ['R','U']:
            row={k:(x if grp=='R' else summary.loc[p,k]-x) for k,x in R.items()}
            rows.append(dict(scene='M8',group=grp,seed=s,budget=b,policy=p,**row))
    csvwrite(dest,pd.DataFrame(rows))
if __name__=='__main__':
    warm()
    with mp.get_context('fork').Pool(int(sys.argv[1])) as pool:
        pending={(s,b) for s in SEEDS for b in (433,849)}
        while pending:
            ready=sorted(j for j in pending if (F/f'M8-{j[0]}-{j[1]}.csv').exists())
            if not ready:
                time.sleep(5)
                continue
            for _ in pool.imap_unordered(replay,ready):pass
            pending.difference_update(ready)
