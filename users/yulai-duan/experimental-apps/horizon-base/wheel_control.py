"""Run python -B wheel_control.py for offline D2 wheel-speed comparisons.

Replay the same C controller with and without a bounded outer speed correction.
Inputs are wheel speeds in m/s at 200 Hz. Write SI traces and comparisons to
results/d2/. No physical driver, support estimator or hardware I/O is included.
"""
import csv
import json
import math

import mujoco as mj
import numpy as np

from bridge import HERE, REASONS, Loop, compile_host, sample
from drive_probe import tire_forces
from operator_input import Operator, Status, Stick
from sim.plant import Case, DT, NAMES, NEUTRAL, Plant, RADIUS, REF, V_MAX

PROFILES = {'nominal': {}, 'lower_friction': {'friction': .5},
            'lag': {'actuator_lag_ms': 10.}}
START = 48  # 0.24 s. Host publishes every eighth tick.
STOP = 464  # First host publication after 2.30 s, matching D1.
MODES = ('baseline', 'ramp', 'pi')


class WheelControl:
    """Experimental outer loop. Leave V4's proportional drive and limits intact.

    Commands and measured speeds are FL, FR, RL, RR in m/s. Call once per 5 ms.
    Zero output after a veto is only the simulator fallback. The original
    validity flag remains authoritative and must accompany each command.
    """
    rate = 1.0     # m/s² on the external reference before feedback
    kp = .02       # dimensionless
    ki = 1.0       # 1/s

    def __init__(self, mode='pi', cap=.010):
        if mode not in MODES or not 0 < cap <= V_MAX:
            raise ValueError('Check mode and correction bound')
        self.mode = mode
        self.cap = cap
        self.ref = np.zeros(4)
        self.integral = np.zeros(4)

    def reset(self):
        self.ref.fill(0.)
        self.integral.fill(0.)

    def update(self, request, measured, *, valid):
        if not valid:
            self.reset()
            return np.zeros(4)
        target, speed = np.asarray(request, float), np.asarray(measured, float)
        if (target.shape != (4,) or speed.shape != (4,) or
                not np.isfinite(target).all() or not np.isfinite(speed).all() or
                np.max(abs(target)) > V_MAX + 1e-7 or np.max(abs(speed)) > 8.):
            self.reset()
            raise ValueError('Invalid simulated wheel packet')
        target = np.clip(target, -V_MAX, V_MAX)
        if self.mode == 'baseline':
            return target
        self.ref += np.clip(target - self.ref, -self.rate * DT, self.rate * DT)
        idle = target == 0.
        self.ref[idle] = 0.  # Leave stopping slew to the original plant.
        if self.mode == 'ramp':
            return self.ref.copy()

        error = self.ref - speed
        # Project integral state onto both the correction budget and available
        # speed headroom, so a sustained error cannot accumulate hidden demand.
        low = np.maximum(-self.cap, -V_MAX - self.ref)
        high = np.minimum(self.cap, V_MAX - self.ref)
        self.integral = np.clip(self.integral + self.ki * DT * error, low, high)
        self.integral[idle] = 0.
        correction = np.clip(self.kp * error + self.integral, low, high)
        correction[idle] = 0.
        return self.ref + correction


class TorquePIPlant(Plant):
    """Alternate drive model adding an integral torque before lag and clipping.

    This experiment assumes the drive could close its own velocity loop using
    local angular speed feedback at the physics rate. Nothing is sent to a bus.
    """
    ki_torque = 12.0  # N m/rad, illustrative one-second integral time

    cap_Nm = .8       # N m, equivalent to 0.010 m/s at V4 gain and radius

    def reset(self, seed=None):
        self.enabled = np.zeros(4, dtype=bool)
        self.integral_Nm = np.zeros(4)
        return super().reset(seed)

    def step(self, command):
        self.enabled = (np.asarray(command[4:]) != 0.) & self.obs.valid
        self.integral_Nm[~self.enabled] = 0.
        return super().step(command)

    def _forces(self):
        if not self.enabled.any():
            return super()._forces()
        omega = self.spin()
        error = self.target[4:] / RADIUS - omega
        kp = self.p['drive_kv_Nm_s_rad']
        limit = self.stall[4:] * np.maximum(0., 1. - abs(omega) / self.free[4:])
        proportional = kp * error
        # Saturated channels cannot integrate further into the torque limit.
        trial = self.integral_Nm + self.ki_torque * self.dt * error
        low = np.maximum(-self.cap_Nm, np.minimum(0., -limit - proportional))
        high = np.minimum(self.cap_Nm, np.maximum(0., limit - proportional))
        self.integral_Nm = np.where(self.enabled, np.clip(trial, low, high), 0.)
        # Same hip demand, actuator lag, torque-speed envelope and linkage
        # reactions as Plant._forces. Only the wheel torque request changes.
        d, p = self.d, self.p
        q, dq = d.qpos[self.hq], d.qvel[self.h]
        hip = p['hip_kp_Nm_rad'] * (self.target[:4] - q) - p['hip_kd_Nm_s_rad'] * dq
        request = np.concatenate((hip, proportional + self.integral_Nm))
        rates = np.concatenate((dq, omega))
        fraction = abs(rates) / self.free
        bounds = self.stall * np.maximum(0., 1. - fraction)
        self.sat += int(np.any(abs(request) > bounds + 1e-10))
        self.overspeed = max(self.overspeed, float(fraction.max()))
        if self.lag < 1.:
            request = self.applied + self.lag * (request - self.applied)
        self.applied = np.clip(request, -bounds, bounds)
        self.peak = np.maximum(self.peak, abs(self.applied))
        self.abs_work += self.dt * np.sum(abs(self.applied * rates))
        drive = self.applied[4:]
        d.qfrc_applied[self.h] = self.applied[:4] + self.support(q) + drive
        d.qfrc_applied[self.k] = drive
        d.qfrc_applied[self.w] = drive


def summarize(rows, direction):
    """Report complete tracking windows only. A veto always fails the trial."""
    veto = next((r for r in rows[START:] if not r['valid']), None)
    heading = rows[-1]['heading_deg']
    goal = math.degrees(direction * .4 * (STOP - START) * DT)
    result = dict(goal_deg=goal, final_deg=heading, veto_s=veto['time_s'] if veto else None,
                  reason=veto['reason'] if veto else None, tracking=None, stop=None,
                  failures=['veto'] if veto else [])
    if veto:
        return result

    def values(part, key):
        return np.array([[r[f'{key}_{w}'] for w in NAMES] for r in part])

    window = [r for r in rows if 1 <= r['time_s'] < 2]
    seen = values(window, 'wheel_m_s')
    error = seen - values(window, 'request_m_s')
    turns = [direction * r['heading_deg'] for r in rows]
    moving = rows[START:STOP]
    excess = abs(values(moving, 'wheel_m_s')) - abs(values(moving, 'request_m_s'))
    result['tracking'] = dict(
        gap_m_s=float(np.mean(seen[:, 1::2] - seen[:, ::2])),
        mean_wheel_m_s=float(seen.mean()), wheel_mae_m_s=float(abs(error).mean()),
        wheel_overshoot_m_s=max(0., float(excess.max())),
        mean_abs_torque_Nm=float(abs(values(window, 'torque_Nm')).mean()),
        mean_abs_long_slip_m_s=float(abs(values(window, 'long_m_s')).mean()),
        mean_abs_lat_slip_m_s=float(abs(values(window, 'lat_m_s')).mean()),
        heading_overshoot_deg=max(0., max(turns) - abs(goal)))
    stopped = rows[STOP + round(.5 / DT):]
    result['stop'] = dict(
        heading_drift_deg=heading - rows[STOP]['heading_deg'],
        travel_m=math.hypot(rows[-1]['x_m'] - rows[STOP]['x_m'],
                            rows[-1]['y_m'] - rows[STOP]['y_m']),
        peak_residual_m_s=max(float(abs(values(stopped, 'wheel_m_s')).max()),
                              max(r['body_m_s'] for r in stopped)))
    # Exploratory software targets only, pending hardware requirements.
    if abs(heading - goal) > max(2., .10 * abs(goal)):
        result['failures'].append('heading')
    if result['tracking']['wheel_mae_m_s'] > .02:
        result['failures'].append('wheel_tracking')
    if result['tracking']['wheel_overshoot_m_s'] > .03:
        result['failures'].append('wheel_overshoot')
    if result['stop']['peak_residual_m_s'] > .02:
        result['failures'].append('residual_motion')
    return result


def run_case(lib, step, direction, mode, *, profile='nominal', cap=.010):
    """Return (summary, 200 Hz rows) for a 3 s D1 drive, turn and stop profile."""
    if direction not in (-1, 0, 1):
        raise ValueError('Expected direction -1, 0 or 1')
    inner = mode == 'torque_pi'
    sim = (TorquePIPlant if inner else Plant)(Case(3.), calibration=PROFILES[profile],
                                             seed=7, physics_dt=step)
    pilot, loop = Operator(1, 1), Loop(lib)
    control = WheelControl('ramp' if inner else mode, cap)
    veto = False
    rows = []
    for tick in range(round(sim.case.seconds / DT)):
        obs = sim.obs
        loads, extra = sim.contacts()
        frame = sample(tick, up=obs.up, gyro=obs.gyro, q=obs.q, dq=obs.dq,
                       wheels=obs.wheel, supported=bool(min(loads) > 1 and not extra),
                       valid=obs.valid, stamp=round(obs.stamp * 1e6))
        goal = None
        if tick >= 40 and tick % 8 == 0 and not veto:
            host = 10**12 + tick * 5_000_000
            moving = START <= tick < STOP
            stick = Stick(tick, host, tick > 40, .24 / .55 if moving else 0.,
                          .5 * direction if moving else 0., 0.)
            goal = pilot.read(host, Status(1, (tick - 1) * 5000, host - 4_000_000), stick)
        decision = loop.step(frame, goal)
        if veto and decision.valid:
            raise RuntimeError('Unexpected recovery after veto')
        if tick >= START and not decision.valid:
            veto = True
        command = control.update(decision.wheel, obs.wheel, valid=decision.valid)
        rot = sim.d.xmat[sim.base].reshape(3, 3)
        heading = math.atan2(-rot[1, 1], -rot[0, 1])
        _, _, slip = tire_forces(sim, heading)
        row = dict(time_s=obs.t, valid=int(decision.valid), reason=REASONS[decision.reason],
                   min_load_N=min(loads), heading_deg=math.degrees(heading),
                   x_m=sim.d.qpos[0], y_m=sim.d.qpos[1], body_m_s=math.hypot(*sim.d.qvel[:2]))
        sim.step([*decision.hip, *command] if decision.valid else NEUTRAL)
        for key, values in [('request_m_s', decision.wheel), ('wheel_m_s', obs.wheel),
                            ('command_m_s', command), ('integral_m_s', control.integral),
                            ('inner_I_Nm', sim.integral_Nm if inner else np.zeros(4)),
                            ('slew_m_s', sim.target[4:]), ('torque_Nm', sim.applied[4:]),
                            ('long_m_s', slip[:, 0]), ('lat_m_s', slip[:, 1])]:
            for wheel, value in zip(NAMES, values, strict=True):
                row[f'{key}_{wheel}'] = float(value) if math.isfinite(value) else None
        rows.append(row)
    report = summarize(rows, direction)
    report.update(mode=mode, cap_m_s=cap if mode == 'pi' else None, step_s=step,
                  profile=profile, direction=direction, peak_torque_Nm=float(max(sim.peak[4:])),
                  bound_hits=sim.bound_hits, resolved=sim.p)
    return report, rows


def main():
    folder = HERE / 'results' / 'd2'
    folder.mkdir(parents=True, exist_ok=True)
    lib = compile_host()
    runs = {}
    for step in (.001, .0005):
        cases = [(profile, direction, mode, .010) for profile in PROFILES
                 for direction in (-1, 0, 1) for mode in (*MODES, 'torque_pi')]
        # Test both sides of the selected correction budget on the same left turn.
        cases += [('nominal', 1, 'pi', cap) for cap in (.005, .020)]
        for profile, direction, mode, cap in cases:
            tag = f'{profile}_{round(step*1e6)}us_{direction}_{mode}_{round(1000*cap)}'
            report, rows = run_case(lib, step, direction, mode, profile=profile, cap=cap)
            runs[tag] = report
            with (folder / f'{tag}.csv').open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            print(tag, round(report['final_deg'], 3), report['veto_s'], report['failures'])
    result = dict(model=REF['revision'], seed=7, mujoco=mj.__version__, numpy=np.__version__,
                  rate_m_s2=WheelControl.rate, kp=WheelControl.kp, ki_per_s=WheelControl.ki,
                  inner_ki_Nm_per_rad=TorquePIPlant.ki_torque,
                  inner_cap_Nm=TorquePIPlant.cap_Nm, runs=runs)
    (folder / 'summary.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
