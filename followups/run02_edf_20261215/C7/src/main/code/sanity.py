from simulation import *
from development import row,checks
from heads import restricted,features
from tree_sources import vector
import inspect
def sanity():
 checks()
 assert duration(1.035,.7)==.72 and duration(12,.7)==8.4 and duration(0,1)==0 and duration(.019,1)==0
 w=world_for('R16',9613000)
 def svc(arm):
  return Head(dict(row('F','R16'),arm=arm))
 t=svc('F');sl=svc('SL');se=svc('SE');hl=svc('HL');pe=svc('PE');pl=svc('PL');bias=svc('BIAS0')
 src=p.rc.external_packet
 def zero(ts,ps,n,prog,biased,speed):
  a=src(ts,ps,n,prog,biased,speed);b=src(ts,ps,n,prog,prog,speed)
  c=restricted(dict(a,native=n,local_paths=n[None],local_weights=np.zeros(1)),'SE')
  for k in ('donor_ids','donor_paths_bias','external_with_bias'):np.testing.assert_array_equal(c[k],b[k])
  return a
 p.rc.external_packet=zero
 for i in range(38):
  o=w.observe(0,i*3.4+.0031)
  purchases=[h.buy(0,o) for h in [t,sl,se,hl,pe,pl,bias]]
  assert all(np.array_equal(purchases[j].center,purchases[0].center) for j in (1,2,3,6))
  tr=t.tracks[0];c=tr.result[2];mu,var=tr.kf_result
  for arm,h in [('SL',sl),('SE',se)]:
   packet=c.copy()
   for k,v in c.items():
    if (arm=='SL' and k.startswith(('donor','external'))) or (arm=='SE' and (k.startswith('local') or k in ('external_with_bias','donor_paths_bias'))):packet[k]=np.full_like(v,100.)
   (val,_),=p.core.sign(restricted(packet,arm),purchases[0].center,o,mu,var,[p.cg.Policy('old',p.PS,.05,1.)])
   assert val==h.raw
  assert sl.extra['donors']==se.extra['local']==0 and hl.extra['source']==t.extra['source']
 p.rc.external_packet=src
 for span in (9.8,10.,10.2):
  for arm in ('F','GC','GH','GA','G14'):
   h=svc(arm)
   for i in range(3):h.buy(0,w.observe(0,i*span/2+.0031))
   assert (h.extra['cg']==14)==(arm in ('GC','G14')) or arm=='GA'
   assert (h.extra['hg']==14)==(arm in ('GH','G14')) or arm=='GA'
   if span>10 and arm in ('F','GC'):assert h.extra['donors']==0
   print(arm,span,h.extra['cg'],h.extra['hg'],h.extra['donors'])
 print('source tests passed')
if __name__=='__main__':sanity()
