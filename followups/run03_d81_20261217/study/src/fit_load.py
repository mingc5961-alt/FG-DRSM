from run03_service import *
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
def bench(k):
    seed=9623001+k//2
    panel=PANELS[k%2]
    mode='OPEN' if k%4<2 else 'EDF'
    t=time.monotonic();cpu=time.process_time()
    a,e,c=simulate('C7-A',panel,seed,'FIT',mode,0. if mode=='OPEN' else CLOCKS['C7'],SCALES['C7-A'])
    ev,ct=packed(e,c)
    rec=dict(k=k,mode=mode,pss_mib=v.pss()/2**20,rss_mib=rss(),size=len(ev)+len(ct),time_s=time.monotonic()-t,cpu_s=time.process_time()-cpu)
    print(rec,flush=True);return rec
if __name__=='__main__':
    t=time.monotonic()
    with ProcessPoolExecutor(8,mp_context=multiprocessing.get_context('fork')) as pool:
        result=list(pool.map(bench,range(8)))
    save(N/'staging/fit/throughput.json',dict(jobs=result,elapsed=time.monotonic()-t,workers=8))
