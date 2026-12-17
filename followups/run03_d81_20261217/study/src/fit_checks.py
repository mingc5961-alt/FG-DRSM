"""Use FIT for reader and ledger regression without constructing any TEST jobs."""
from audit import *
def check(arm):
    panel='R16';seed=9623005
    w=world(panel,seed,'FIT')
    for mode in ('OPEN','EDF'):
        sec=0 if mode=='OPEN' else CLOCKS[arm.split('-')[0]]
        scale=SCALES[arm]
        a,ev,c=simulate(arm,panel,seed,'FIT',mode,sec,scale)
        stage=N/'staging/readback'
        job=dict(arm=arm,mode=mode,panel=panel,seed=seed,clock='NA' if mode=='OPEN' else 'HIST',scale=scale,stage='FIT',seconds=sec)
        files=lambda j:tuple(stage/(arm+mode+s) for s in ['.json','.zst','.npy.zst'])
        f,e,path=files(job);eb,cb=packed(ev,c)
        write(e,eb);write(path,cb)
        obj=dict(job=job,signature=digest(job),summary=a,event_sha=sha(e),trajectory_sha=sha(path))
        save(f,dict(obj,checksum=digest(obj)))
        checked=bind(audit_job,location=files,receipt=bind(receipt,location=files))
        o=checked(job,arm!='F' or (M/'F-Phys432/inner.json').exists())
        print(arm,mode,o['centers'],o['life_hash'],o['hold']['events'],flush=True)
if __name__=='__main__':check(sys.argv[1])
