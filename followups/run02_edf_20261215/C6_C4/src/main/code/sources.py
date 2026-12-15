from binding import *
import inspect,textwrap
from functools import lru_cache
def track_type(r):
 return track(r.get('arm',r['method']))
@lru_cache(None)
def track(arm):
 code=textwrap.dedent(inspect.getsource(p.m.Track.paid))
 def replace(a,b):
  nonlocal code
  assert code.count(a)==1,a
  code=code.replace(a,b)
 env=dict(vars(p.m))
 gate='float(np.clip(100/max(v[0],.1),6,14))' if arm=='GA' else '14.'
 cg=gate if arm in ('G14','GC','GA') else '10.'
 hg=gate if arm in ('G14','GH','GA') else '10.'
 hint='None' if arm in ('HINT0','PE') else 'hint'
 original=inspect.getsource(p.m.old_external)
 old=original.replace('n,cov,hint):','n,cov,hint,gate):').replace(']>10:',']>gate:')
 assert old!=original and ']>gate:' in old
 exec(old,env)
 replace('ex=old_external(h,n,cov,hint)',f'self.cg={cg};self.hg={hg}\n        ex='+('n' if arm=='PL' else f'old_external(h,n,cov,{hint},self.cg)'))
 if arm=='PE':replace('self.old_gate.update(t,p,n,ex,local)','self.old_gate.update(t,p,n,ex,n)')
 replace("bank=rc.external_packet(tlist,pos,n,rc.integral(v),rc.integral(np.maximum(0,v+local_v4['speed_bias'])),v[0])",
  """self.bias=local_v4['speed_bias']
    self.loc_ids=list(weights)
    progress=rc.integral(v)
    biased=rc.integral(np.maximum(0,v+self.bias))
    bank=rc.external_packet(tlist,pos,n,progress,biased,v[0])""" if hg=='10.' else
  """self.bias=local_v4['speed_bias']
    self.loc_ids=list(weights)
    bank=packet_gate(tlist,pos,n,rc.integral(v),rc.integral(np.maximum(0,v+self.bias)),v[0],self.hg)""")
 if hg!='10.':
  packet=inspect.getsource(p.panel.published_packet).replace('external_packet(times,positions,native,progress,biased_progress,speed):','packet_gate(times,positions,native,progress,biased_progress,speed,gate):').replace('>10+TOL','>gate+TOL')
  assert '>gate+TOL' in packet
  tmp=dict(vars(p.rc));exec(packet,tmp);env['packet_gate']=tmp['packet_gate']
 exec(code,env)
 class Variant(p.ReceiptTrack):
  def paid(self,*args,**kwargs):
   self.result=env['paid'](self,*args,**kwargs)
   return self.result
 return Variant
