from e5base import *
import sys
sys.path.insert(0,os.environ['OUT']+'/code')
import v2_common as v
d=read(Path(os.environ['E5'])/'config/design.json')
assert d['grid']==grid
budgets=[225,321,433,513,609,705,801,849,945]
slots={}
for b in budgets:
 t=v.sensing_starts(b)+v.p.closed.COST
 assert len(t)==b and min(np.diff(t))>v.p.closed.COST and t[-1]<=180
 slots[str(b)]=dict(n=int(sum(t<=170)),digest=v.digest(t.tolist()))
fixed={a:read(Path(os.environ['OUT'])/'choices.json')[a+'.849.32x32']['scale'] for a in d['arms']}
fixed.update({'C4-81':1.,'C7-81':.9})
assert all(x in grid for x in fixed.values())
write('config/design.json',dict(seeds=d['seeds'],budgets=budgets,slots=slots,fixed=fixed,targets=[1.5,1.],margin=.8,grid=grid,bootstrap=d['bootstrap'],objective='mean loaded EDF across R16/M8; ties lower max risk then lower alpha; require all 4 cells; no reselection',base=sha(Path(os.environ['E5'])/'config/design.json')),True)
print(slots,fixed)
