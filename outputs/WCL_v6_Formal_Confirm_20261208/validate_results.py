from common import *
from panels import GRID,INFO
import csv
def audit():
    f=D/'module1_closed_loop';n_receipts=0;world_rows=0;other_zero=0
    for s in SEEDS:
        for g in LOCK['scenes']:
            for b in (849,433):
                z=pd.read_csv(f/f'{g}-{s}-{b}.csv').query("group=='all'").set_index('policy')
                v=pd.read_csv(f/f'{g}-{s}-{b}.receipts.csv.gz',float_precision='round_trip')
                assert set(z.index)=={p.tag for p in policies(b)}==set(v.policy)
                assert len(v)==b*len(z) and v.groupby('prefix').center_hash.nunique().max()==1
                # Rebuild selections from the archived full-precision EDF deadlines.
                u=v.pivot(index='receipt',columns='policy',values='uid')
                holds=v.pivot(index='receipt',columns='policy',values='hold').loc[:,u.columns].to_numpy()
                us=u.to_numpy();ends=closed.SLOTS[np.array(closed.calendar(b))]+closed.COST
                ix=np.arange(len(z));expiry=np.zeros((len(z),16));origins=np.zeros_like(expiry)
                for j,t in enumerate(ends):
                    if j>=16:
                        eligible=expiry==expiry.min(axis=1)[:,None]
                        expected=np.where(eligible,origins,np.inf).argmin(axis=1)
                        np.testing.assert_array_equal(us[j],expected)
                    origins[ix,us[j]]=t;expiry[ix,us[j]]=t+holds[j]
                for tag,tr in v.groupby('policy',sort=False):
                    row=z.loc[tag];valid=tr.dropna(subset='life_s')
                    np.testing.assert_array_equal(tr.tick,closed.calendar(b));np.testing.assert_array_equal(tr.receipt,np.arange(b))
                    assert tr.uid.iloc[:16].tolist()==list(range(16)) and len(valid)==row.scored
                    assert abs(100*(valid.hold>valid.life_s+1e-8).mean()-row.risk_pct)<1e-9
                    assert int((tr.hold==0).sum())==row.zero and sum(row[f'src{i}'] for i in range(4))==b
                    if b==433 and row.arm==PS and row.calibration=='mixed':other_zero+=int(row.zero-row.rank_collapse-row.geometric_20ms)
                n_receipts+=len(v);world_rows+=len(z)
    assert world_rows==48*2*(45+4)
    assert n_receipts==96*(849*45+433*4)
    z=pd.read_csv(D/'module3_real_flight/screening.csv');assert len(z)==z.flight_id.nunique()==270
    module2_checks=0
    for s in SEEDS:
        for g in LOCK['scenes']:
            path=D/'module2_fixed_prefix'/f'{g}-{s}.npz'
            raw=pd.read_csv(path.with_suffix('.csv'))
            with np.load(path) as f:
                np.testing.assert_array_equal(raw.key,f['keys'])
                assert f['holds'].shape==(45,len(raw)) and (f['holds']>=0).all() and (f['holds']<=10).all()
                for k in ['Cheng Margin','Zhang BAB-AR','Direct Quantile GBDT']:
                    assert np.isfinite(f[k]).all() and f[k].shape[1]==len(raw)
            module2_checks+=len(raw)
    lat=pd.read_csv(D/'module4_latency/updates.csv.gz')
    assert len(lat)==3*5094 and set(lat.groupby('arm').size())=={5094}
    out=dict(version=LOCK['version'],parent_seeds=48,worlds=96,world_budget_shards=192,policy_worlds=world_rows,closed_loop_receipts=n_receipts,edf_selections_verified=n_receipts,
        default_433_unclassified_zero=other_zero,fixed_prefix_count=module2_checks,amov_candidates=270,amov_eligible=int(z.eligible.sum()),
        idf_dates=8,idf_logs=18,latency_observations=len(lat),bootstrap_unit='parent seed / acquisition day',bootstrap_repetitions=4000,bootstrap_seed=12072026)
    jsonwrite(D/'result_audit.json',out)
if __name__=='__main__':audit()
