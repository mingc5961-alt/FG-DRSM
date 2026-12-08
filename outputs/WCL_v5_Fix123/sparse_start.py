from closed_grid import *
def main():
    parts=[pd.read_csv(OUT/folder/f'{g}-{s}-433.csv') for s in DEV for g in SCENES for folder in ['worlds','sparse_extra']]
    d=pd.concat(parts);d=d[~d.calibration.isin(['dense','strict_dense'])]
    a=d.groupby(['policy','scene'])[['load_650_mbps','risk_pct']].mean().unstack()
    good=a.risk_pct.max(1)<=5
    pick=a.load_650_mbps.min(1)[good].idxmax()
    import json
    lock=dict(sparse_policy=pick,dev=[int(v) for v in DEV],risk={k:float(v) for k,v in a.loc[pick,'risk_pct'].items()},
              throughput={k:float(v) for k,v in a.loc[pick,'load_650_mbps'].items()})
    (OUT/'sparse_lock.json').write_text(json.dumps(lock,indent=2),encoding='utf8')
    print(lock,flush=True)
    for s in TEST[:3]:
        for g in SCENES:run((g,s,433))
if __name__=='__main__':main()
