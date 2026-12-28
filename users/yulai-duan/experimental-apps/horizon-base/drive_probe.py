"""Run python -B drive_probe.py to diagnose the V4 steering gap offline.

Replay the scripted 0.24 m/s turn through the C controller and MuJoCo. Write
per-tick SI CSV and a JSON summary to results/d1/. Contact forces and the
unloaded rotor reference are simulation diagnostics only. No device I/O.
"""
import csv
import json
import math

import mujoco as mj
import numpy as np

from bridge import HERE, REASONS, Loop, compile_host, sample
from operator_input import Operator, Status, Stick
from sim.plant import Case, DT, NAMES, NEUTRAL, Plant, RADIUS, REF


class DriveProbe(Plant):
    """Observe the unmodified plant and an isolated rotor for each drive."""

    def __init__(self, step, variant):
        if variant not in ('baseline', 'double_limit', 'elliptic'):
            raise ValueError('Unknown drive probe variant')
        self.isolated = None  # Plant.reset calls _forces before initialization.
        changes = {'drive_torque_scale': 2.0} if variant == 'double_limit' else {}
        super().__init__(Case(3.), calibration=changes, seed=7, physics_dt=step)
        if variant == 'elliptic':
            self.m.opt.cone = mj.mjtCone.mjCONE_ELLIPTIC
            self.reset()
        if self.lag != 1 or self.p['spin_friction_loss_Nm'] or self.p['sensor_delay_ticks']:
            raise ValueError('Probe requires zero lag, joint friction loss and sensor delay')
        self.isolated = np.zeros(4)
        self.inertia = self.m.dof_M0[self.w]
        self.damping = self.m.dof_damping[self.w]
        self.clips = 0

    def _forces(self):
        super()._forces()
        if self.isolated is None:
            return
        omega = self.spin()
        desired = self.target[4:] / RADIUS
        kv = self.p['drive_kv_Nm_s_rad']
        self.limit = self.stall[4:] * np.maximum(0., 1. - abs(omega) / self.free[4:])
        self.raw = kv * (desired - omega)
        self.clips += int(np.count_nonzero(abs(self.raw) > self.limit + 1e-10))

        # Replay the same post-slew target on independent fixed-axle rotors.
        # Implicit viscous damping matches the integrator's one-DOF update.
        free_limit = self.stall[4:] * np.maximum(0., 1. - abs(self.isolated) / self.free[4:])
        torque = np.clip(kv * (desired - self.isolated), -free_limit, free_limit)
        self.isolated = ((self.inertia * self.isolated + self.dt * torque)
                         / (self.inertia + self.dt * self.damping))


def tire_forces(sim, heading):
    """Resolve tire forces and contact-point velocity in the horizontal yaw frame."""
    d = sim.d
    c, s = math.cos(heading), math.sin(heading)
    axes = np.array(((c, s), (-s, c)))  # horizontal forward, left
    force, jac = np.empty(6), np.empty((3, sim.m.nv))
    yaw_drive = yaw_scrub = 0.
    slip = np.zeros((4, 2))
    load = np.zeros(4)
    for i, contact in enumerate(d.contact):
        mj.mj_contactForce(sim.m, d, i, force)
        if force[0] <= 0:
            continue
        for side, geom in enumerate(contact.geom):
            if geom not in sim.tires:
                continue
            idx = sim.tires.index(geom)
            # Contact force points toward geom 2. Reverse it for geom 1.
            world = contact.frame.reshape(3, 3).T @ force[:3]
            fx, fy = axes @ (world[:2] if side else -world[:2])
            x, y = axes @ (contact.pos - d.xpos[sim.base])[:2]
            yaw_drive -= y * fx
            yaw_scrub += x * fy
            mj.mj_jac(sim.m, d, jac, None, contact.pos, sim.wheels[idx])
            slip[idx] += force[0] * (axes @ (jac[:2] @ d.qvel))
            load[idx] += force[0]
    # Weighted contact velocity for the stationary floor. No contact means no slip sample.
    slip = np.divide(slip, load[:, None], out=np.full_like(slip, np.nan),
                     where=load[:, None] > 0)
    return yaw_drive, yaw_scrub, slip


def trace(lib, step, direction, variant='baseline', *, probe=DriveProbe):
    """Run a fresh probe(step, variant) on the same mirrored or straight schedule."""
    if direction not in (-1, 0, 1):
        raise ValueError('Expected -1, 0 or 1')
    sim = probe(step, variant)
    pilot, loop = Operator(1, 1), Loop(lib)
    rows = []
    veto = False
    for tick in range(round(sim.case.seconds / DT)):
        obs = sim.obs
        loads, extra = sim.contacts()
        frame = sample(tick, up=obs.up, gyro=obs.gyro, q=obs.q, dq=obs.dq,
                       wheels=obs.wheel, supported=bool(min(loads) > 1 and not extra),
                       valid=obs.valid, stamp=round(obs.stamp * 1e6))
        goal = None
        if tick >= 40 and tick % 8 == 0 and not veto:
            host = 10**12 + tick * 5_000_000
            status = Status(1, (tick - 1) * 5000, host - 4_000_000)
            moving = 48 <= tick < round((sim.case.seconds - .7) / DT)
            goal = pilot.read(host, status, Stick(tick, host, tick > 40,
                              .24 / .55 if moving else 0., .5 * direction if moving else 0., 0.))
        decision = loop.step(frame, goal)
        if veto and decision.valid:
            raise RuntimeError('Unexpected recovery after veto')
        if tick >= 48 and not decision.valid:
            veto = True

        rot = sim.d.xmat[sim.base].reshape(3, 3)
        heading = math.atan2(-rot[1, 1], -rot[0, 1])
        drive, scrub, slip = tire_forces(sim, heading)
        row = dict(tick=tick, time_s=obs.t, valid=int(decision.valid),
                   reason=REASONS[decision.reason], min_load_N=min(loads),
                   yaw_rad=heading, active_yaw_rad_s=loop.state.yaw,
                   drive_yaw_Nm=drive, lateral_yaw_Nm=scrub)
        isolated = sim.isolated * RADIUS
        old_clips = sim.clips
        sim.step([*decision.hip, *decision.wheel] if decision.valid else NEUTRAL)
        # Observations are at tick start. Actuator quantities refer to its last
        # substep. Count clipped wheel-substeps over the entire 5 ms interval.
        row['wheel_clips'] = sim.clips - old_clips
        for key, values in [('req_m_s', decision.wheel), ('free_m_s', isolated),
                            ('obs_m_s', obs.wheel), ('slew_m_s', sim.target[4:]),
                            ('raw_Nm', sim.raw), ('applied_Nm', sim.applied[4:]),
                            ('limit_Nm', sim.limit), ('load_N', loads),
                            ('long_slip_m_s', slip[:, 0]), ('lat_slip_m_s', slip[:, 1])]:
            for wheel, value in zip(NAMES, values, strict=True):
                row[f'{key}_{wheel}'] = float(value) if math.isfinite(value) else None
        rows.append(row)
    return rows


def summary(rows):
    """Keep interrupted trials visible and exclude them from the 1–2 s comparison."""
    fault = next((r for r in rows if r['tick'] >= 48 and not r['valid']), None)
    report = dict(veto_s=fault['time_s'] if fault else None,
                  reason=fault['reason'] if fault else None,
                  active_request_deg=math.degrees(sum(r['active_yaw_rad_s'] for r in rows) * DT),
                  heading_deg=math.degrees(rows[-1]['yaw_rad'] - rows[0]['yaw_rad']),
                  wheel_clips=sum(r['wheel_clips'] for r in rows), window=None)
    window = [r for r in rows if 1. <= r['time_s'] < 2.]
    if len(window) != round(1 / DT) or not all(r['valid'] for r in window):
        return report

    def values(key):
        return np.array([[r[f'{key}_{wheel}'] for wheel in NAMES] for r in window])

    def gap(key):
        return float(np.mean(values(key) @ np.array([-.5, .5, -.5, .5])))

    report['window'] = dict(
        request_delta_m_s=gap('req_m_s'), slew_delta_m_s=gap('slew_m_s'),
        free_delta_m_s=gap('free_m_s'), loaded_delta_m_s=gap('obs_m_s'),
        mean_wheel_m_s=float(values('obs_m_s').mean()),
        mean_abs_long_slip_m_s=float(abs(values('long_slip_m_s')).mean()),
        mean_abs_lat_slip_m_s=float(abs(values('lat_slip_m_s')).mean()),
        mean_abs_torque_Nm=float(abs(values('applied_Nm')).mean()),
        min_limit_Nm=float(values('limit_Nm').min()),
        drive_yaw_Nm=float(np.mean([r['drive_yaw_Nm'] for r in window])),
        lateral_yaw_Nm=float(np.mean([r['lateral_yaw_Nm'] for r in window])))
    return report


def main():
    out = HERE / 'results' / 'd1'
    out.mkdir(parents=True, exist_ok=True)
    lib = compile_host()
    runs = {}
    for step in (.001, .0005):
        for label, direction, variant in [('straight', 0, 'baseline'), ('left', 1, 'baseline'),
                                          ('right', -1, 'baseline'), ('left', 1, 'double_limit'),
                                          ('left', 1, 'elliptic')]:
            tag = f'{label}_{round(step * 1e6)}us_{variant}'
            rows = trace(lib, step, direction, variant)
            with (out / f'{tag}.csv').open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            runs[tag] = summary(rows)
            print(tag, runs[tag]['heading_deg'], runs[tag]['veto_s'])
    result = dict(model=REF['revision'], seed=7, mujoco=mj.__version__,
                  numpy=np.__version__, runs=runs)
    (out / 'summary.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
