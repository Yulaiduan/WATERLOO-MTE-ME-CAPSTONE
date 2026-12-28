"""Run python -B steering_isolation.py for a V4 steering sensitivity experiment.

Print JSON comparing dimensionless lateral friction and wheel velocity gain
(N m s/rad) at fixed longitudinal friction. SI data from three-second virtual
turns and straight runs only. No measured tire data or device interface.
"""
from functools import partial
import json
import math

import mujoco as mj
import numpy as np

from drive_probe import DriveProbe, compile_host, summary, trace
from sim.plant import DT, LIMITS, REF, V_MAX
from steering_budget import budget, geometry


class DirectionalProbe(DriveProbe):
    """Flat floor, elliptic contact and tire tangents aligned with chassis yaw."""

    def __init__(self, step, variant, *, lateral, gain):
        if variant != 'elliptic' or not all(math.isfinite(x) and x > 0 for x in (lateral, gain)):
            raise ValueError('Expected elliptic contact, positive friction and positive gain')
        super().__init__(step, variant)
        if (self.m.opt.integrator != mj.mjtIntegrator.mjINT_IMPLICITFAST or
                self.p['command_delay_ticks'] or self.p['friction'] != .7):
            raise ValueError('Requires V4 implicitfast, zero delay and longitudinal friction 0.7')
        self.p['drive_kv_Nm_s_rad'] = gain
        self.lateral = lateral
        self.floor = self.m.geom('floor').id
        self.force = np.empty(6)

    def _forward(self):
        """Replace only tire tangents before assembling and solving constraints."""
        m, d = self.m, self.d
        mj.mj_fwdPosition(m, d)
        # Horizontal projection of body -Y. The world floor's default tangents
        # remain fixed as the vehicle turns, unlike the wheel directions.
        c, s = -d.xmat[self.base, 1], -d.xmat[self.base, 4]
        norm = math.hypot(c, s)
        if not norm > 1e-8:
            raise RuntimeError('No horizontal heading')
        c, s = c / norm, s / norm
        for contact in d.contact:
            if contact.geom[1] not in self.tires:
                continue  # Retain other contacts for the normal support check.
            if contact.geom[0] != self.floor or contact.frame[2] < .999999 or contact.dim != 3:
                raise RuntimeError('Expected flat three-component floor contact')
            contact.frame[3:] = (c, s, 0., -s, c, 0.)
            contact.friction[1] = self.lateral

        # Position evaluation already built the default contact constraints.
        # Rebuild island-local data too or the solver can use stale friction.
        mj.mj_makeConstraint(m, d)
        mj.mj_island(m, d)
        mj.mj_projectConstraint(m, d)
        mj.mj_forwardSkip(m, d, mj.mjtStage.mjSTAGE_POS, 0)
        for i, contact in enumerate(d.contact):
            if contact.geom[1] in self.tires:
                mj.mj_contactForce(m, d, i, self.force)
                normal, forward, left = self.force[:3]
                if not math.hypot(forward / .7, left / self.lateral) <= normal + 1e-6:
                    raise RuntimeError('Tire force outside specified friction ellipse')

    def step(self, command):
        """Specialize the zero-delay plant for the custom contact solve."""
        cmd = np.asarray(command, float)
        if cmd.shape != (8,) or not np.isfinite(cmd).all() or not self.obs.valid:
            raise ValueError('Require complete command and current simulated observation')
        desired = np.concatenate((np.clip(cmd[:4], *LIMITS), np.clip(cmd[4:], -V_MAX, V_MAX)))
        self.bound_hits += int(np.any(cmd != desired))
        d = self.d
        for _ in range(self.substeps):
            self.target += np.clip(desired - self.target, -self.slew, self.slew)
            self._forces()
            self._forward()
            mj.mj_implicit(self.m, d)
            err = d.qpos[self.hq + 1] + 2 * d.qpos[self.hq] - math.pi
            self.max_coupling = max(self.max_coupling, float(abs(err).max()))
        self.tick += 1
        self._forward()  # The 200 Hz support decision must use the same contacts.
        if (d.warning.number.any() or abs(d.time - self.tick * DT) > 1e-8 or
                not np.isfinite(d.qpos).all() or not np.isfinite(d.qvel).all()):
            raise RuntimeError(f'Invalid integration at tick {self.tick}')
        return self._sense()


def run(lib, dimensions, step, direction, lateral, gain):
    """Match the D1 command schedule. Omit scores for any interrupted trial."""
    probe = partial(DirectionalProbe, lateral=lateral, gain=gain)
    rows = trace(lib, step, direction, 'elliptic', probe=probe)
    result = budget(rows, *dimensions)
    result.update(step_s=step, direction=direction, lateral_mu=lateral,
                  drive_gain_Nm_s_rad=gain, wheel_clips=sum(r['wheel_clips'] for r in rows))
    if result['window'] is not None:
        obs = summary(rows)
        for key in ('mean_wheel_m_s', 'free_delta_m_s', 'slew_delta_m_s', 'mean_abs_torque_Nm',
                    'mean_abs_lat_slip_m_s', 'mean_abs_long_slip_m_s', 'drive_yaw_Nm', 'lateral_yaw_Nm'):
            result['window'][key] = obs['window'][key]
        result['final_heading_deg'] = obs['heading_deg']
    return result


def main():
    lib, dimensions = compile_host(), geometry()
    runs = [run(lib, dimensions, step, direction, lateral, gain)
            for step in (.0005, .001) for lateral in (.70, .525, .35, .07)
            for gain in (12, 16) for direction in (1, -1, 0)]
    print(json.dumps(dict(fixture=REF['revision'], mujoco=mj.__version__, numpy=np.__version__,
                          seed=7, cone='elliptic', longitudinal_mu=.70, track_m=dimensions[0],
                          wheelbase_m=dimensions[1], window_s=[1, 2], runs=runs),
                     allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
