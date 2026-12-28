"""Run python -B steering_load.py to audit V4 wheel loading in mirrored turns.

Print JSON for dimensionless lateral friction and solver impedance sweeps.
Forces (N), moments (N m), yaw (rad/s) and utilization come from virtual
flat-floor contacts only. No measured tire stiffness or hardware interface.
"""
import json
import math

import mujoco as mj
import numpy as np

from drive_probe import NAMES, REF, compile_host, trace
from steering_budget import END, START, budget, geometry
from steering_isolation import DirectionalProbe


def utilization(normal, forward, left, mu_x, mu_y):
    """Fraction of the contact force ellipse used at one loaded point."""
    if (not all(math.isfinite(v) for v in (normal, forward, left, mu_x, mu_y))
            or min(normal, mu_x, mu_y) <= 0):
        raise ValueError('Expected finite forces, positive load and positive friction')
    return math.hypot(forward / mu_x, left / mu_y) / normal


class LoadProbe(DirectionalProbe):
    """Read solved forces at observation time without changing the drive law."""

    def __init__(self, step, variant, *, lateral, ratio):
        if not math.isfinite(ratio) or ratio <= 0:
            raise ValueError('Expected positive finite impedance ratio')
        super().__init__(step, variant, lateral=lateral, gain=12)
        self.m.opt.impratio = ratio
        self.reset()  # Apply the ratio to the initial forward solve as well.

    def reset(self, seed=None):
        self.load_samples = []
        return super().reset(seed)

    def _sense(self):
        obs = super()._sense()
        if START <= self.tick < END:
            self.load_samples.append(self._contact_sample())
        return obs

    def _contact_sample(self):
        m, d = self.m, self.d
        values = np.full((4, 9), np.nan)
        jac = np.empty((3, m.nv))
        for i, ct in enumerate(d.contact):
            if ct.geom[1] not in self.tires or ct.efc_address < 0:
                continue
            mj.mj_contactForce(m, d, i, self.force)
            n, fx, fy = self.force[:3]
            if n <= 0:
                continue
            j = self.tires.index(ct.geom[1])
            if np.isfinite(values[j, 0]):
                raise RuntimeError('Expected one loaded point per ellipsoid on the flat floor')
            use = utilization(n, fx, fy, *ct.friction[:2])
            axes = ct.frame.reshape(3, 3)
            x, y = axes[1:] @ (ct.pos - d.xpos[self.base])
            # Project the full point reaction onto this wheel's spin coordinate.
            mj.mj_jac(m, d, jac, None, ct.pos, self.wheels[j])
            spin = self.w[j]
            reaction = self.force[:3] @ axes @ jac[:, spin]
            err = reaction - d.qfrc_constraint[spin]
            k = ct.efc_address
            values[j] = (n, fx, fy, use, -y * fx, x * fy, reaction, err,
                         d.efc_R[k + 2] / d.efc_R[k + 1])
        return values


def run(lib, dimensions, step, direction, lateral, ratio):
    """Score only complete, supported runs on the matched 200 Hz clock."""
    sim = LoadProbe(step, 'elliptic', lateral=lateral, ratio=ratio)
    rows = trace(lib, step, direction, 'elliptic', probe=lambda *_: sim)
    report = budget(rows, *dimensions)
    report.update(step_s=step, direction=direction, lateral_mu=lateral, impratio=ratio,
                  wheel_clips=sum(r['wheel_clips'] for r in rows))
    window = report['window']
    if window is None:
        return report
    a = np.asarray(sim.load_samples)
    if a.shape != (END - START, 4, 9) or not np.isfinite(a).all():
        raise RuntimeError('Incomplete tire record on supported trial')
    if np.max(abs(a[:, :, 7])) > 1e-7:
        raise RuntimeError('Contact torque disagrees with the wheel constraint reaction')
    # The existing drive trace resolves yaw in world coordinates before
    # projecting onto the chassis. Cross-check both signs at every tick.
    for col, key in ((4, 'drive_yaw_Nm'), (5, 'lateral_yaw_Nm')):
        moments = a[:, :, col].sum(axis=1)
        if not np.allclose(moments, [r[key] for r in rows[START:END]], atol=1e-7, rtol=0):
            raise RuntimeError('Contact moments disagree with the drive trace')
        window[key] = float(moments.mean())
    window['max_spin_error_Nm'] = float(np.max(abs(a[:, :, 7])))
    window['lateral_to_longitudinal_R'] = float(a[:, :, 8].mean())
    window['corners'] = {}
    for wheel, series in zip(NAMES, a.transpose(1, 0, 2), strict=True):
        n, fx, fy, use, _, _, spin, _, _ = series.T
        window['corners'][wheel] = dict(
            normal_N=float(n.mean()), forward_N=float(fx.mean()), left_N=float(fy.mean()),
            reaction_Nm=float(spin.mean()), peak_use=float(use.max()),
            fraction_at_limit=float(np.mean(use >= .999)))
    return report


def main():
    lib, dimensions = compile_host(), geometry()
    runs = [run(lib, dimensions, step, direction, lateral, ratio)
            for step in (.0005, .001) for direction in (1, -1)
            for lateral in (.7, .525, .35, .07) for ratio in (1, 4)]
    print(json.dumps(dict(fixture=REF['revision'], mujoco=mj.__version__, numpy=np.__version__,
                          seed=7, cone='elliptic', longitudinal_mu=.70, gain_Nm_s_rad=12,
                          window_s=[1, 2], runs=runs), allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
