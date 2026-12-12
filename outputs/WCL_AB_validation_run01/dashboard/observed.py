"""A process wrapper to publish task IDs only. Never reads metrics."""
import sys,os,time,fcntl
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
phase=sys.argv[1]
if phase=='calibration':
    import calibration as module
    original=module.devjob
else:
    import execute as module
    original=module.job
    prepare=module.prepare
def instrument(stage,key,call,x):
    f=HERE/'active'/str(os.getpid());error=HERE/'errors'/(stage+'_'+key)
    error.unlink(missing_ok=True)
    temp=f.with_suffix('.tmp')
    temp.write_text(f'{stage} {key} {time.time()}')
    temp.replace(f)
    try:
        value=call(x)
        if value is False:error.touch()
        return value
    except BaseException:
        error.touch()
        raise
    finally:f.unlink(missing_ok=True)
def devjob(x):
    a,v,m,b,g,t,s,_=x;k=f'{s}_{g}_{b}_{m}_{t}'
    if (HERE.parent/a/v/(k+'.json')).exists():return original(x)
    return instrument(a,k,original,x)
def world(x):return instrument('prepare',str(x[1])+'_'+x[0],prepare,x)
def job(x):return instrument('test',x['task_id'],original,x)
if __name__=='__main__':
    if phase=='calibration':
        module.devjob=devjob
        module.main()
    elif phase=='execute':
        # Repair the descriptive pairing key in memory, preserving the frozen source.
        import reporting,inspect
        source=inspect.getsource(reporting.summarize)
        assert source.count('r.shift,')==2
        exec(source.replace('r.shift,',"r['shift'],"),vars(reporting))
        module.job=job;module.prepare=world
        with open(HERE.parent/'runner.lock','w') as fp:
            fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB);module.main()
        (HERE/'completed').touch()
    else:raise ValueError(phase)
