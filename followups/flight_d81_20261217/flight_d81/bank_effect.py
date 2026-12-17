"""Isolate paired bank changes within F. All day indices and issued windows are fixed."""
from summarize import *
df=pd.read_csv(R/'by_day_unique.csv',float_precision='round_trip')
df=df[df.arm=='F']
records=[]
for g in DAYS:
    for cad in (3.4,6.7):
        z=df[(df.panel==g)&(df.cadence==cad)]
        xs={}
        for bank in banks[g]:
            zz=z[z.bank==bank].sort_values('day')
            assert list(zz.day)==list(DAYS[g])
            xs[bank]=curves(zz)
        a,b,c=banks[g]
        for left,right in [(a,c),(b,c),(a,b)]:
            for k,x in xs[left].items():
                y=xs[right][k]
                bad=k=='risk_pp' and (np.ptp(x)<1e-14 or np.ptp(y)<1e-14)
                records.append(dict(panel=g,cadence=cad,left=left,right=right,days=len(zz),metric=k,**b5.stats(x-y,bad)))
                if cad==6.7:assert np.max(np.abs(x-y))<1e-10,(g,cad,k,x[0],y[0])
export('paired_F_banks',records)
