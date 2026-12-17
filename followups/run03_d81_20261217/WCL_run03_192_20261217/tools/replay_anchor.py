"""Independent, single-seed Linux adapter. Requires restored env, released CPU models
and the original run02 F files from run02/experiment.py. Writes only to a new folder.
"""
import argparse, json, os, sys
from pathlib import Path
from collections import defaultdict
from types import FunctionType
from check_run02 import SEED,PANELS,require,sha,rows,ref_files,compare

def bind(f,**updates):
    return FunctionType(f.__code__,dict(f.__globals__,**updates),f.__name__,f.__defaults__,f.__closure__)

def main():
    ap=argparse.ArgumentParser()
    for k in ['edf','root_models','anchor_f','dest']: ap.add_argument('--'+k.replace('_','-'),required=True,type=Path)
    a=ap.parse_args()
    require(sys.flags.optimize==0,'Do not disable assertions')
    a.dest.mkdir(parents=True,exist_ok=False)
    meta,records=ref_files(a.edf)
    out=Path(os.environ['OUT'])
    sys.path.insert(0,str(out/'code'))
    for f in ['binding.py','v2_common.py','simulation.py','heads.py','ledger.py']:
        require(sha(out/'code'/f)==sha(a.edf/'C7/src/main/code'/f),'code mismatch '+f)
    import v2_common as v
    import simulation, heads
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    import gpu_models as gm
    from foundation_service import DeepService
    import zstandard
    require(sha(gm.__file__)=='9f24e2d21699a79ec4e3dce38988f2bf605111376851ebb945813eab9342bd85','gpu_models.py mismatch')
    require(sha(out/'final_lock.json')=='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143','lock mismatch')
    original={r['task_id']:r for r in rows(out/'evaluation.csv') if r['task_id'] in
              {f'R{i:04}_{SEED}' for i in (65,66,81,82)}}
    require(len(original)==4,'F reference missing')
    actual=[]
    def add(arm,g,s,w,scale):
        require(s['censored']==46 and s['opportunities']==s['returned']==849 and len(s['users'])==16,'bad counts')
        actual.append(dict(arm=arm,panel=g,seed=SEED,mode='EDF',budget=849,world=w,scale=scale,
                      min_user=min(x['bits'] for x in s['users'])/180e6,**{k:s[k] for k in
                      ('events','issued','eligible','effective','mbps','delay_s','centers','prefix_hash')}))
    for k,r in original.items():
        obj=v.read(a.anchor_f/(k+'.json'));s=obj['summary'];res=obj['result']
        require(v.digest({t:x for t,x in obj.items() if t!='checksum'})==obj['checksum'],k+' checksum')
        require(sha(a.anchor_f/(k+'.zst'))==obj['event_sha'],k+' event')
        require(res['arm']=='F' and int(res['budget'])==849 and res['seed']==SEED,k)
        g=res['panel'];w=meta[f'physical-v1-{SEED}-{g}.npz']
        require(obj['world_sha']==w['sha'],k+' world')
        for key in ('prefix_hash','centers','events','eligible','issued'):
            require(str(s[key])==r[key],k+' '+key)
        for key in ('mbps','effective'):require(abs(float(s[key])-float(r[key]))<1e-6,k+' '+key)
        if res['mode']=='EDF':add('F',g,s,obj['world_sha'],res['scale'])
    print('F OPEN/EDF 4/4 matched',flush=True)
    def denied(*args,**kwargs):raise RuntimeError('Unexpected online retrieval in D1')
    v.p.warm()
    v.p.m.legacy.old_bank=v.p.rc.public_bank=v.p.m.legacy.source.query=v.p.rc.external_packet=denied
    for arm,folder in [('C4','C6_C4'),('C7','C7')]:
        base=a.root_models/folder/'models'
        p=base/'FG-DSRM'/arm/'cpu-retrain-001'
        q=v.read(p/'inner.json')
        weight=p/'model.safetensors'
        require(sha(weight)==v.read(p/'training.json')['weight_sha256']==q['weight_sha256'] and q['n']==432,arm+' weight')
        gm.CACHE=base
        if arm=='C7':
            files=list((base/'amazon/chronos-2').glob('*/model.safetensors'))
            require(len(files)==1 and sha(files[0])=='ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42','Chronos base')
        model=gm.restore(gm.Light(arm) if arm=='C4' else gm.foundation(arm,'cpu'),weight).eval().requires_grad_(False)
        require(all(x.device.type=='cpu' and x.dtype==torch.float32 for x in model.parameters()),'CPU fp32')
        lock=v.read(a.edf/folder/'results/test_lock.json')
        scale=lock['scales'][arm];sec=lock['clocks'][arm]
        class Service(DeepService):
            def __init__(self,row,factor,trees=None):
                self.model,self.q=model,q['levels']['0.05']
                self.arm,self.device,self.scale=arm,'cpu',factor
                self.heads=defaultdict(v.p.core.OnlineTrack)
                self.hist=defaultdict(lambda:([],[]))
                self.extra={}
            def buy(self,uid,o):
                pred=super().buy(uid,o)
                self.extra={'raw':pred.hold}
                pred.hold=heads.duration(pred.hold,self.scale)
                return pred
        # Same binding strategy as the original fit.py sanity check. No state is shared across worlds.
        run=bind(simulation.run,Head=Service,reset_bank=lambda:None)
        simulate=bind(v.simulate,run=run)
        for g in PANELS:
            f=v.worldfile(g,SEED);m=meta[f.name]
            require(sha(f)==m['sha'],f.name)
            w=v.world_for(g,SEED)
            require(v.stress.physical_hash(w)==m['world'] and list(w.groups)==m['groups'],'physical hash '+g)
            # NATIVE passes run02's old bank enum. Service has no retrieval; all four lookup hooks above raise.
            r=dict(arm=arm,method=arm,bank='NATIVE',variant='BASE',block='TEST',panel=g,budget='849',
                   mode='CLOSED',schedule='EDF',delay='NEW_P95',seconds=sec,aperture='32x32',
                   amc='ARCHIVE',pilot='ARCHIVE',shift='NONE',load_mbps='650',world=w)
            s,ev,_=simulate(dict(mode='EDF',budget='849',panel=g),SEED,r,scale)
            require(len(ev)==849 and sum('L' in x for x in ev)==803,'events')
            add(arm,g,s,m['sha'],scale)
            v.write(a.dest/(arm+'_'+g+'.zst'),zstandard.ZstdCompressor(3).compress(v.encode(ev)))
            v.save(a.dest/(arm+'_'+g+'.json'),s)
            print(arm,g,s['events'],s['effective'],s['mbps'],flush=True)
    v.table(a.dest/'anchor_actual.csv',actual)
    bad=compare(actual,records)
    v.save(a.dest/'verdict.json',dict(pass_gate=not bad,seed=SEED,F_open=2,edf=len(actual),
                                  mismatch=bad,adapter_sha=sha(__file__),python=sys.version,torch=torch.__version__))
    require(not bad,'BLOCKED: '+str(bad))
    print('PASS: F OPEN x2 and F/C4/C7 EDF x6')

if __name__=='__main__':main()
