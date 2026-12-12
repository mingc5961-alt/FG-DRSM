"""Offline GNSS sampling sensitivity on the same eligible trace windows."""
from binding import *
from fixed_replay import ORIG_WINS
from scipy.interpolate import PchipInterpolator
from engine import angles,array_gain
def raw(unit,scene):
    if scene=='IDF_DS':
        return [(t,x) for t,x,_ in p.panel.idf_parts(unit)]
    w=ORIG_WINS[unit]
    data=pd.read_csv(p.panel.fr.source_path(unit))
    t=data.time.to_numpy()-w['first_t']
    xy=p.panel.fr.horizontal(data.real_lat,data.real_long,w['site_ref'])
    x=np.column_stack([xy,data.gps_z.to_numpy()-w['ground_z']])-w['station_enu']
    lo=np.flatnonzero(np.isclose(t,0,atol=1e-7))[0]
    hi=lo+np.searchsorted(t[lo:],180.)+1
    return [(t[lo:hi],x[lo:hi])]
def compare(unit,scene,plans):
    result=[]
    for lap,((t,x),qs) in enumerate(zip(raw(unit,scene),plans),1):
        gap=np.diff(t)
        if not np.all(gap>0):raise ValueError('non-increasing GNSS samples '+unit)
        interp=PchipInterpolator(t,x)
        for q in qs:
            if q.end<t[0] or q.end+10>t[-1]:continue
            pos=interp(q.end);v=interp(q.end,1)
            ray=pos/np.linalg.norm(pos)
            item=dict(unit=unit,lap=lap,t=q.end,median_dt=np.median(gap),max_gap=gap.max(),
                      distance=np.linalg.norm(pos),transverse=np.linalg.norm(v-ray*(v@ray)),incidence=abs(ray[0]))
            for mode,ms in [('raw',0)]+[(k,j) for k in ('linear','pchip') for j in (10,20,40)]:
                age=t[(t>=q.end)&(t<=q.end+10)]-q.end if ms==0 else np.arange(10000//ms+1)*ms/1000
                true=interp(q.end+age) if mode=='pchip' else p.panel.fr.linear(t,x,q.end+age)
                pred=p.panel.fr.linear(np.arange(21)*.5,q.center,age)
                bad=10*np.log10(1024/array_gain(angles(pred),angles(true),(32,32)))>3
                item[mode+str(ms)]=float(age[max(0,bad.argmax()-1)] if bad.any() else age[-1])
            result.append(item)
    return result
