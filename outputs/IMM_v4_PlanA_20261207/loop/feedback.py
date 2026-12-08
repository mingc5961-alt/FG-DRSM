"""Online calibration from a newly paid position. No dense trajectory enters this module."""
from collections import Counter

import numpy as np


def measured_loss(plan, age, xyz):
    """32x32 UPA loss using the new paid observation as the endpoint label."""
    node = min(float(age) * 2, 20.)
    left = int(node)
    pointing = plan[left] + (node-left)*(plan[min(20,left+1)]-plan[left])
    direction = np.asarray(xyz)/np.linalg.norm(xyz) - pointing/np.linalg.norm(pointing)
    duv = direction[1:]
    factor = np.prod(np.square(np.sinc(16*duv)/np.sinc(duv/2)))
    return float(-10*np.log10(max(factor, 1e-12)))


class EndpointCalibration:
    """ACI for eligible pre-expiry endpoints, with the known purchase propensity."""

    def __init__(self, enabled=True, target=.05, step=.005):
        self.enabled = enabled
        self.target = target
        self.alpha = target
        self.step = step
        self.counts = Counter()
        self.weighted_failures = 0.
        self.total_weight = 0.

    def settle(self, record, paid_time, paid_position, propensity=1., delayed=False):
        if record is None:
            return
        age = paid_time-record.end
        if not 0 < propensity <= 1 or age <= 0:
            raise ValueError('Invalid endpoint propensity or age')
        if delayed:
            self.counts['delayed_paid'] += 1
            if 0 < age <= 10:
                self.counts['delayed_measurable'] += 1
                self.counts['delayed_bad'] += int(measured_loss(record.center, age, paid_position) > 3)
            return
        if age >= record.hold:
            self.counts['outside_issued_period'] += 1
            return
        failure = int(measured_loss(record.center, age, paid_position) > 3)
        weight = 1/propensity
        self.total_weight += weight
        self.weighted_failures += weight*failure
        self.counts['eligible_paid'] += 1
        self.counts['eligible_bad'] += failure
        if self.enabled:
            self.alpha = float(np.clip(self.alpha+self.step*weight*(self.target-failure), .01, .20))

    def summary(self):
        risk = 100*self.weighted_failures/self.total_weight if self.total_weight else None
        return dict(**self.counts, effective_weight=self.total_weight,
                    weighted_endpoint_risk_pct=risk, last_alpha=self.alpha)
