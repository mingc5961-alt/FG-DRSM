from panel import *
import model
original_bank=m.legacy.old_bank
original_public=m.rc.public_bank
rows=[]
for scene,units in [('AMOVFLY',wins),('IDF_DS',logs)]:
    for unit in units:
        u,paid,ix,tr,rev,day,hz=field(scene,unit)
        for mode in ['val','lodo','historical']:
            if mode=='val':
                m.legacy.old_bank=original_bank;m.rc.public_bank=original_public;m.rc.external_packet=published_packet;m.legacy.source.query=published_query
            else:swap_bank(scene,day,mode=='historical')
            original=m.legacy.source.query
            hits=[]
            def counted(*a,**kw):
                packet=original(*a,**kw);hits.append(packet is not None and len(packet['flight_ids'])>0)
                return packet
            m.legacy.source.query=counted
            src=[];centers=[];track=m.Track(); eligible=[]
            for o in paid:
                hits.clear()
                (plan,_),_,c=track.paid(o,True,False,True)
                src.append([bool(hits and hits[-1]),bool(c['donor_count'])])
                eligible.append(len(track.hist)>=3 and track.hist[-1].t-track.hist[-3].t<=10+1e-9)
                centers.append(plan)
            with np.load(DIR/f'{mode}-{scene}-{unit}-849.npz') as a:
                np.testing.assert_array_equal(np.stack(centers)[ix],a['plan'])
                np.testing.assert_array_equal(np.array(src)[ix,1],a['src']%2==1)
            vals=np.array(src)[ix];n=len(ix);el=np.sum(np.array(eligible)[ix])
            rows.append(dict(panel=scene,unit=unit,day=day,mode=mode,n=n,eligible=el,center_hits=vals[:,0].sum(),tube_hits=vals[:,1].sum()))
pd.DataFrame(rows).to_csv(D/'retrieval_hit_audit.csv',index=False)

