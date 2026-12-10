"""Reuse immutable TabPFN weights while fitting preprocessing afresh on each paid prefix."""
from functools import lru_cache
import torch
from gpu_models import CACHE,tabpfn_center

@lru_cache(maxsize=2)
def specs(device):
    from tabpfn.base import ModelSpecs,initialize_tabpfn_model
    path=next((CACHE/'Prior-Labs/TabPFN-v2-reg').glob('*/*.ckpt'))
    models,configs,dist,settings=initialize_tabpfn_model(str(path),'regressor',devices=[torch.device(device)])
    return ModelSpecs(models[0],configs[0],settings,dist)

def center(times,positions,device):
    from tabpfn import TabPFNRegressor
    model=TabPFNRegressor(model_path=specs(device),device=device,n_estimators=1,random_state=17,n_preprocessing_jobs=1)
    return tabpfn_center(times,positions,device,model=model)
