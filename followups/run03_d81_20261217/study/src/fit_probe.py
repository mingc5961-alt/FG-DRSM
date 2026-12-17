from run03_service import *
def probe(name,arm,panels):
    root=N/'staging/fit'/name
    start=time.monotonic()
    for panel in panels:
        t0=time.monotonic();cpu=time.process_time()
        a,e,c=simulate(arm,panel,9623000,'FIT','EDF',CLOCKS[arm.split('-')[0]],SCALES[arm],True)
        ev,ct=packed(e,c)
        rec,coords=unpacked(ev,ct)
        assert np.array_equal(c,coords) and len(rec)==849
        key=arm+'_'+panel
        a.update(seconds=time.monotonic()-t0,cpu_s=time.process_time()-cpu,peak_rss_mib=rss(),pss_mib=v.pss()/2**20,
                 bytes_stored=len(ev)+len(ct)+len(v.encode(a)),future_test=True,packed_sha=hashlib.sha256(ev+ct).hexdigest())
        save(root/(key+'.json'),a)
        print(v.now(),name,key,a['seconds'],a['cpu_s'],a['peak_rss_mib'],a['bytes_stored'])
    print('total',time.monotonic()-start)
if __name__=='__main__':probe(sys.argv[1],sys.argv[2],sys.argv[3:])
