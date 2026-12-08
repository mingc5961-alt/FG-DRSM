"""Prior IMM dual-memory system: time-parameterized donors and full 3D mature residuals."""
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

BASE=Path(__file__).resolve().parents[1]
WORK=BASE.parents[1]/'work'
sys.path[:0]=[str(WORK/'three_role_history'),str(WORK/'raw180'),
              str(BASE.parent/'WCL_v4_仿真验证_20261207/换骨干')]
import generate_candidates as source
from lap_phase import phase_features
from memory_model import base, replay, external_inputs, combine
from imm_paths import angular_widths
from gate_plan_a import GateState


@lru_cache(maxsize=1)
def old_bank():
    traces,tree=source.phase.external.bank()
    return traces,tree,source.phase.TurnIndex(traces)


class HistoricalCenter:
    def __init__(self):
        self.hist=[[] for _ in range(16)]
        self.laps=[base.Lap() for _ in range(16)]
        self.gates=[GateState(0,metric='position') for _ in range(16)]
        self.weights=np.load(BASE.parent/'IMM主线_Pre2至Pre6_20261207/external/imm_external.npy')

    def update(self,uid,obs,candidate):
        native=candidate['native']
        hist=self.hist[uid]
        base.append_fix(hist,self.laps[uid],obs,native)
        temporal,strict,deltas,ends=base.memory(hist)
        visit=replay.visit_extension(hist,strict,deltas,ends)
        weights=base.both(base.weights(temporal,ends),base.weights(visit,ends),ends)
        local=base.corrected(native,weights,deltas)
        t=np.array([fix.t for fix in hist])
        xyz=np.array([fix.pos for fix in hist])
        external=native
        if len(t)>=3 and t[-1]-t[-3]<=10.:
            hint=phase_features(xyz,t)[-1]
            packet=source.query(xyz,t,40,hint,*old_bank())
            if packet is not None:
                n=len(packet['flight_ids'])
                lib={}
                for key in ('paths','costs','stretches'):
                    v=np.asarray(packet[key])
                    lib[key]=np.full((1,8,*v.shape[1:]),np.nan)
                    lib[key][0,:n]=v
                width=angular_widths(native[None],candidate['cov'][None])
                features=external_inputs(native[None],width,lib,np.ones(1,dtype=bool))
                external=native+combine(self.weights,features)[0][0]
        return self.gates[uid].update(obs.t,obs.position,native,external,local)
