"""Per-service paid track variants. Original functions and globals remain immutable."""
from binding import *
import inspect,textwrap
from types import SimpleNamespace
def track_type(row):
    src=row['center_sources'];v=row['variant'];hint=row['lap_hint']
    if src=='EL' and hint!='OFF' and not v.startswith('GATE_'):return p.ReceiptTrack
    if src not in ('NONE','E','L','EL'):raise ValueError(src)
    code=textwrap.dedent(inspect.getsource(p.m.Track.paid))
    def replace(old,new):
        nonlocal code
        if code.count(old)!=1:raise ValueError(old)
        code=code.replace(old,new)
    if hint!='ON':replace('ex=old_external(h,n,cov,hint)','ex=old_external(h,n,cov,None)')
    if src=='NONE':replace('old,name=self.old_gate.update(t,p,n,ex,local)',"old,name=n,'native'")
    elif src=='E':replace('self.old_gate.update(t,p,n,ex,local)','self.old_gate.update(t,p,n,ex,n)')
    elif src=='L':replace('self.old_gate.update(t,p,n,ex,local)','self.old_gate.update(t,p,n,n,local)')
    env=dict(vars(p.m))
    if v.startswith('GATE_'):
        limit={'GATE_6S':'6.','GATE_14S':'14.','GATE_ADAPT':'float(np.clip(100/max(v[0],.1),6,14))'}[v]
        replace('ex=old_external(h,n,cov,hint)','gate='+limit+'\n        ex=old_external(h,n,cov,hint,gate)')
        replace("bank=rc.external_packet(tlist,pos,n,rc.integral(v),rc.integral(np.maximum(0,v+local_v4['speed_bias'])),v[0])",
                "bank=packet_gate(tlist,pos,n,rc.integral(v),rc.integral(np.maximum(0,v+local_v4['speed_bias'])),v[0],gate)")
        old=inspect.getsource(p.m.old_external).replace('n,cov,hint):','n,cov,hint,gate):').replace(']>10:',']>gate:')
        packet=inspect.getsource(p.panel.published_packet).replace('external_packet(times,positions,native,progress,biased_progress,speed):','packet_gate(times,positions,native,progress,biased_progress,speed,gate):').replace('>10+TOL','>gate+TOL')
        tmp=dict(vars(p.rc));exec(packet,tmp);env['packet_gate']=tmp['packet_gate'];exec(old,env)
    exec(code,env)
    class Variant(p.ReceiptTrack):
        def paid(self,*args,**kwargs):
            self.result=env['paid'](self,*args,**kwargs)
            return self.result
    return Variant
