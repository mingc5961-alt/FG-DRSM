"""Measure the reduced study on this cgroup while a single GPU training process is active."""
from fit_load import *
if __name__=='__main__':
    t=time.monotonic()
    with ProcessPoolExecutor(11,mp_context=multiprocessing.get_context('fork')) as workers:
        data=list(workers.map(bench,range(8,19)))
    seconds=time.monotonic()-t
    save(N/'staging/parallel11.json',dict(jobs=data,elapsed=seconds,workers=11))
    print('elapsed',seconds,'throughput',39600/seconds,'pss MiB',sum(x['pss_mib'] for x in data))
