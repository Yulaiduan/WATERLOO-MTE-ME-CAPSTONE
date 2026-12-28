"""python -B support_probe.py prints E1 support diagnostics using the V4 MuJoCo fixture.
Compare tilt and hip position (rad) with simulated support at 200 Hz. Thresholds
are illustrative millimetres. The estimates have no path to controller decisions.
"""
import json

import mujoco as mj
import numpy as np

from bridge import Loop, compile_host, sample
from exercise import exercise
from sim.plant import DT, NEUTRAL, Plant
from state_estimation import aligned, axle_heights_m

STEPS = (.001, .0005)
THRESHOLDS_MM = (.1, 2.)


def spread_mm(frame):
    # The simulated IMU is already in body axes. No force or support input.
    z = axle_heights_m(aligned(frame, np.eye(3)))
    if z is None:
        raise ValueError('Expected valid IMU and hip data in this diagnostic')
    return float(np.ptp(z) * 1000)


class Probe(Loop):
    """Collect the geometric diagnostic in parallel with the original C loop."""

    def __init__(self, lib):
        super().__init__(lib)
        self.spread = []
        self.support = []
        self.first_active = None

    def step(self, frame, goal):
        self.spread.append(spread_mm(frame))
        self.support.append(bool(frame.supported))
        decision = super().step(frame, goal)
        if decision.valid and self.first_active is None:
            self.first_active = len(self.spread)-1
        return decision


def score(spread, support, start, delay, threshold_mm):
    """Score the last available diagnostic against current support on each tick."""
    if delay < 0 or start < delay or not start < len(spread) == len(support):
        raise ValueError('No complete comparison window')
    values = np.asarray(spread)[start-delay:len(spread)-delay]
    if not np.isfinite(values).all():
        raise ValueError('Nonfinite spread')
    alarm = values > threshold_mm
    loss = ~np.asarray(support[start:], dtype=bool)
    return dict(delay_ms=delay*DT*1000, threshold_mm=threshold_mm, ticks=len(values),
                loss_ticks=int(loss.sum()), false_stops=int((alarm & ~loss).sum()),
                missed_losses=int((~alarm & loss).sum()))


def replay(lib, case, step):
    probe = Probe(lib)
    trial = exercise(lib, case, step=step, loop=probe)
    fault = trial['fault']
    if fault and fault['reason'] != 'support':
        raise RuntimeError(f"Unexpected fault {fault}")
    # Score the active interval and its first veto. Exclude the stand fallback.
    end = fault['tick'] + 1 if fault else len(probe.spread)
    scores = [score(probe.spread[:end], probe.support[:end], probe.first_active, d, t)
              for t in THRESHOLDS_MM for d in (0, 1)]
    return dict(case=case, physics_ms=step*1000, fault=fault, first_tick=probe.first_active,
                peak_spread_mm=max(probe.spread[probe.first_active:end]), scores=scores)


def lift_sweep(step):
    """Impose static pose offsets from a common settled stand, without integrating them."""
    s = Plant('stand', physics_dt=step)
    for _ in range(round(1/DT)):
        s.step(NEUTRAL)
    pose = s.d.qpos.copy()
    rows = []
    # Final case raises the chassis and all four wheels with fixed joint angles.
    for angle_deg, rise_mm in [(0., 0.), (.1, 0.), (.25, 0.), (5., 0.), (0., 30.)]:
        s.d.qpos[:] = pose
        s.d.qpos[2] += rise_mm / 1000
        s.d.qpos[s.hq[0]] += np.deg2rad(angle_deg)
        s.d.qpos[s.hq[0]+1] -= 2*np.deg2rad(angle_deg)
        s.d.qvel[:] = 0
        s._forces()
        mj.mj_forward(s.m, s.d)
        loads, other = s.contacts()
        if other:
            raise RuntimeError('Unexpected non-wheel contact during pose sweep')
        frame = sample(0, up=s.d.xmat[s.base, 6:9], gyro=s.d.sensordata[:3],
                       q=s.d.qpos[s.hq], dq=s.d.qvel[s.h], wheels=np.zeros(4),
                       supported=False, valid=True, stamp=0)
        rows.append(dict(hip_delta_deg=angle_deg, chassis_rise_mm=rise_mm,
                         spread_mm=spread_mm(frame), normal_N=loads.tolist()))
    return rows


def main():
    lib = compile_host()
    report = [dict(physics_ms=step*1000, lift=lift_sweep(step),
                   traces=[replay(lib, case, step) for case in ('turn', 'strip')])
              for step in STEPS]
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
