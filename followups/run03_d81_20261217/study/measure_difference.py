import json, os
from pathlib import Path
import numpy as np
h=Path(os.environ["FG_HOME"])/'new'
info={}
for cell in ('R0065','R0066'):
    case=cell+'_9624000.npz'
    x,y=(np.load(h/sub/'details'/case) for sub in ['native_01','e5_02'])
    result={}
    for field in ('input','center'):
        a,b=x[field],y[field]
        assert len(a)==len(b)==849
        changed=np.flatnonzero(np.any((a!=b).reshape(849,-1),axis=1))
        first=int(changed[0])
        result[field]=dict(max_abs=float(abs(a-b).max()),count=len(changed),first_1based=first+1,
                           native=a[first].tolist(),compatible=b[first].tolist())
        if field=='center':result[field].update(max_l2_m=float(np.linalg.norm(a-b,axis=2).max()))
        else:result[field].update(max_xyz_m=float(abs(a[:,2:5]-b[:,2:5]).max()),max_covariance=float(abs(a[:,5:]-b[:,5:]).max()))
        print(cell,field,{k:v for k,v in result[field].items() if not isinstance(v,list)})
    info[cell]=result
(h/'study/cpu_discrepancy.json').write_text(json.dumps(info,indent=2)+'\n')
