"""Run python -B -m cad.f03_steering DYNAMIC.zip --mode belt for F03 shaft tests.

Use the moving-carrier belt model with a trusted local export. The legacy
mode name 'cad' denotes a shaft-only counterfactual. JSON gives signed rad/s,
m/s, N, N m and s. Assumed servo, ideal couplings and V4 contact only.
No hardware signs, stops, motor measurements or controller changes.
"""
import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np

from cad.assembly_import import require
from cad.assembly_steering import Rolling
from cad.f03_trials import FourCorner, corner_data, fixture_range
from combined_control import Trial
from drive_probe import DT, NAMES, compile_host, summary, trace
from sim.plant import RADIUS
from standing_trials import Profile
from steering_budget import END, START, budget, geometry


CASES = ('wheel', 'input', 'legacy_target', 'weaker_servo', 'higher_scrub')


class InputDrive(Rolling):
    """Compare the wheel reference and a speed loop on the input coordinate."""

    def __init__(self, data, step, case):
        require(case in CASES, 'Unknown steering case')
        self.case_name = case
        # u = a*(pi - hip) - b*spin. With knee_dot = -2*hip_dot,
        # wheel speed = spin_dot - hip_dot, measured relative to chassis.
        a, b = data[1][0]
        self.ratio, self.carrier = -b, -(a+b)
        require(np.isfinite([a, b]).all() and np.isclose(abs(b), 3., rtol=.001),
                'Expected three input turns per wheel turn')
        super().__init__(data, step)
        if case == 'higher_scrub':
            self.lateral = .85
            self.reset()

    def _build(self):
        corner = FourCorner(self.data, Trial(force_N=0., physics_s=self.dt),
                            Profile(force_N=0., delay_ms=0))
        require(corner.p == self.p, 'Different fixture settings')
        self.inputs = np.array([corner.m.joint(n+'_input').dofadr[0] for n in NAMES])
        self.rows, self.offset = corner.rows, corner.offset
        return corner.m, corner.initial_pose

    def reset(self, seed=None):
        self.motor = []
        self.angles = []
        self.clips = 0
        self.peak_relation = 0.
        self.hip_min, self.hip_max = np.inf, -np.inf
        return super().reset(seed)

    def _sense(self):
        obs = super()._sense()
        if START <= self.tick < END:
            self.angles.append(np.pi-self.d.qpos[self.hq])
        return obs

    def _residual(self):
        error = self.rows @ self.d.qpos - self.offset
        self.peak_relation = max(self.peak_relation, float(abs(error).max()))
        h = np.pi - self.d.qpos[self.hq]
        self.hip_min, self.hip_max = min(self.hip_min, h.min()), max(self.hip_max, h.max())

    def _forces(self):
        self._residual()
        clips = self.clips
        super()._forces()
        if self.case_name == 'wheel':
            return
        # Replace the virtual wheel force before the contact solve. Only
        # the shaft's clipping count applies. Ignore the V4 free rotor trace.
        d = self.d
        self.clips = clips
        d.qfrc_applied[self.h] -= self.applied[4:]
        d.qfrc_applied[self.k] = d.qfrc_applied[self.w] = 0.
        u = d.qvel[self.inputs]
        g = self.ratio
        command_ratio = np.copysign(.75, g) if self.case_name == 'legacy_target' else g
        desired = command_ratio*self.target[4:]/RADIUS + self.carrier*d.qvel[self.h]
        factor = 2/3 if self.case_name == 'weaker_servo' else 1.
        gain = self.p['drive_kv_Nm_s_rad'] * factor / g**2
        raw = gain * (desired-u)
        limit = self.stall[4:]/abs(g) * np.maximum(0., 1.-abs(u)/(abs(g)*self.free[4:]))
        torque = np.clip(raw, -limit, limit)
        d.qfrc_applied[self.inputs] = torque
        self.clips += int(np.count_nonzero(abs(raw) > limit + 1e-10))
        # Keep the trace's drive fields in wheel-equivalent units at fixed hip.
        self.raw, self.limit, self.applied[4:] = raw*g, limit*abs(g), torque*g
        if self.tick == START + len(self.motor) and self.tick < END:
            self.motor.append(np.stack((desired, u, torque)))


def delta(x):
    """Mean right minus left for samples ordered FL, FR, RL and RR."""
    return float(np.mean(x @ [-.5, .5, -.5, .5]))


def evaluate(sim, rows, direction):
    """Report measured speed differences through each stage on one clock."""
    require(len(rows) == round(3/DT) and direction in (-1, 0, 1), 'Invalid rolling trial')
    track, length = geometry()
    sim._residual()  # Include the pose after the last integration step.
    result = budget(rows, track, length)
    result.update(case=sim.case_name, direction=direction, step_ms=1000*sim.dt,
                  lateral_mu=sim.lateral, clips=sim.clips, peak_relation_rad=sim.peak_relation,
                  hip_range_deg=np.rad2deg([sim.hip_min, sim.hip_max]).tolist())
    w = result['window']
    if w is None:
        return result
    require(sim.clips == 0 and sim.reaction_error < 1e-7, 'Torque clipping or inconsistent reaction')
    loads, rates = np.asarray(sim.load_samples), np.asarray(sim.rates)
    require(loads.shape == (END-START, 4, 9) and np.isfinite(loads).all()
            and rates.shape == (END-START, 5, 4) and np.isfinite(rates).all(),
            'Incomplete load or rate trace')
    angles = np.array(sim.angles)
    require(angles.shape == (END-START, 4) and np.isfinite(angles).all(), 'Incomplete hip trace')
    u, shaft, hip, spin, rim = rates.transpose(1, 0, 2)
    expected = -sim.data[1] @ np.stack((hip, spin), axis=1)
    error = np.abs(expected-rates[:, :2]).max()
    require(error < 1e-4 and sim.peak_relation < 1e-4, 'Shaft coupling mismatch')
    motion = summary(rows)['window']
    for key in ('mean_wheel_m_s', 'mean_abs_long_slip_m_s', 'mean_abs_lat_slip_m_s',
                'drive_yaw_Nm', 'lateral_yaw_Nm'):
        w[key] = motion[key]
    w.update(mean_input_rad_s=float(u.mean()), mean_intermediate_rad_s=float(shaft.mean()),
             peak_shaft_error_rad_s=float(error), min_load_N=float(loads[:, :, 0].min()),
             right_minus_left_hip_deg=float(np.rad2deg(delta(angles))),
             peak_contact_use=float(loads[:, :, 3].max()))
    require(all(x*direction > 0 if direction else abs(x) < 1e-6 for x in
                (w['desired_rad_s'], w['actual_rad_s'], w['delivered_delta_m_s'])),
            'Inconsistent steering direction or straight drift')
    if sim.case_name == 'wheel':
        return result
    motor = np.asarray(sim.motor)
    require(motor.shape == (END-START, 3, 4) and np.isfinite(motor).all(), 'Incomplete motor trace')
    goal, speed, torque = motor.transpose(1, 0, 2)
    require(np.array_equal(u, speed), 'Misaligned input samples')
    g = sim.ratio
    base = sim.carrier * hip
    mapped = (goal-base) * RADIUS / g
    delivered = (speed-base) * RADIUS / g

    req, mapped_gap, delivered_gap = w['request_delta_m_s'], delta(mapped), delta(delivered)
    w.update(mean_mapped_speed_m_s=float(mapped.mean()), mapped_delta_m_s=mapped_gap,
             shaft_delta_m_s=delivered_gap, mean_abs_input_torque_Nm=float(abs(torque).mean()),
             mean_abs_input_error_rad_s=float(abs(goal-speed).mean()),
             mean_abs_carrier_torque_Nm=float(abs(torque*sim.carrier).mean()),
             peak_power_error_W=float(abs(torque*(u - base - g*rim)).max()),
             peak_rim_disagreement_m_s=float(abs(delivered-rim*RADIUS).max()))
    require(w['peak_rim_disagreement_m_s'] < 1e-5, 'Wheel rate inconsistent with transmission')
    if direction:
        require(req*direction > 0 and mapped_gap*direction > 0, 'Bad mapped command')
        w.update(command_fraction=mapped_gap/req, tracking_fraction=delivered_gap/mapped_gap)
    return result


def report(path, mode, *, mate_range=False):
    data = corner_data(path, mode, mate_range=mate_range)
    lib, runs = compile_host(), []
    for step in (.0005, .001):
        for case in CASES:
            for direction in (1, -1, 0):
                sim = InputDrive(data, step, case)
                rows = trace(lib, step, direction, 'elliptic', probe=lambda *_: sim)
                runs.append(evaluate(sim, rows, direction))
    return dict(sha256=data[2], mode=mode, fixture_hip_deg=fixture_range(data),
                window_s=[1, 2], mass_kg=float(sim.m.body_mass.sum()),
                input_per_wheel=sim.ratio, input_per_hip=sim.carrier,
                nominal_input_gain_Nm_s_rad=sim.p['drive_kv_Nm_s_rad']/sim.ratio**2,
                vetoes=sum(r['window'] is None for r in runs), runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--mode', choices=('belt', 'cad'), required=True,
                        help='belt uses moving carriers, cad is a shaft-only counterfactual')
    parser.add_argument('--mate-range', action='store_true',
                        help='simulate the V127 A06 range, leaving controller limits unchanged')
    args = parser.parse_args()
    try:
        result = report(args.archive, args.mode, mate_range=args.mate_range)
        print(json.dumps(result, indent=2, allow_nan=False))
        return int(result['vetoes'] > 0)
    except (ValueError, KeyError, OSError, BadZipFile, ParseError, RuntimeError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
