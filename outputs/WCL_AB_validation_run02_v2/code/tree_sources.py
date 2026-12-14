"""Adapters for run01 revised_heads.features and regression_model. Use on NEW copies only."""
import math
import numpy as np
SOURCES=('0','L','E','EL')
def packet_for(packet,source):
    """Input: single unmodified paid packet. The steering plan is shared outside this function."""
    if source not in SOURCES:raise ValueError(source)
    c=packet.copy()
    if source=='EL':return c
    native=np.asarray(packet['native'])
    if 'L' not in source:
        c.update(local_paths=np.broadcast_to(native,np.shape(c['local_paths'])).copy(),
                 local_weights=np.zeros_like(c['local_weights']),local_count=0)
        if 'speed_bias' in c:c['speed_bias']=0.
    if 'E' not in source:
        paths=np.broadcast_to(native,np.shape(c['donor_paths_bias'])).copy()
        c.update(donor_paths=paths,donor_paths_bias=paths.copy(),external=native.copy(),
                 external_with_bias=native.copy(),donor_weights=np.zeros_like(c['donor_weights']),
                 donor_costs=np.full(np.shape(c['donor_costs']),np.inf),donor_count=0,
                 ext_valid=False,coarse_count=0)
        for k in ['donor_ids','donor_anchors']:
            if k in c:c[k]=np.full_like(c[k],-1)
    elif source=='E':
        # The frozen external_packet shares retrieval IDs across both mappings.
        c['donor_paths_bias']=np.asarray(packet['donor_paths']).copy()
        c['external_with_bias']=np.asarray(packet['external']).copy()
    return c

def vector(features,packet,plan,obs,mu,var,source,validate=True):
    x=np.asarray(features(packet_for(packet,source),plan,obs,mu,var))
    if validate:
        if x.shape!=(635,) or not np.isfinite(x).all():raise ValueError('feature schema')
        if 'E' not in source:
            if x[505]!=1e5 or x[633]!=0 or np.any(x[378:505]!=0):raise ValueError('external leak')
        if 'L' not in source:
            if x[634]!=0 or np.any(x[506:633]!=0):raise ValueError('local leak')
        if source=='0':
            np.testing.assert_allclose(x[84:168],x[168:252],rtol=1e-10,atol=1e-12)
    return x

def correction(predicted,life):
    residual=np.asarray(predicted,float)-np.asarray(life,float)
    if residual.ndim!=1 or not np.isfinite(residual).all():raise ValueError('bad residuals')
    rank=math.ceil(95*(len(residual)+1)/100)
    if rank>len(residual):raise ValueError('too few calibration samples')
    return float(np.sort(residual)[rank-1])

def fit_pair(model_factory,source,fit_x,fit_y,cal_x,cal_y):
    """Call once per restricted source, in exact archived data order. Full model stays frozen."""
    if source not in ('0','L','E'):raise ValueError('never refit EL')
    if fit_x.shape!=(38544,635) or cal_x.shape!=(12848,635):raise ValueError('old fit split')
    if np.shape(fit_y)!=(38544,) or np.shape(cal_y)!=(12848,):raise ValueError('old truth shape')
    tree=model_factory().fit(fit_x,fit_y)
    q=correction(tree.predict(cal_x),cal_y)
    return {'DQ_'+source:(tree,0.),'CQR_'+source:(tree,q)}
