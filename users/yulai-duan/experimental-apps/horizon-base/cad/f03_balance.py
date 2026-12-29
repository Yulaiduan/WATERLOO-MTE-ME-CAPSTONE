"""Run python -B -m cad.f03_balance DYNAMIC.zip with a V127 Dynamic export.

Print signed steady turn balances and held-out predictions in SI units
(rad/s, m, N m). The linear comparison assumes parallel wheels, the ideal
moving belts and loaded, unsaturated contacts. Offline fixture only.
"""
import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np

from cad.assembly_import import require
from cad.f03_steering import InputDrive, delta, evaluate
from cad.f03_trials import corner_data
from drive_probe import NAMES, compile_host, trace
from sim.plant import RADIUS
from steering_budget import END, START, geometry


class Turn(InputDrive):
    """Scale only the post-mixer left/right difference before the existing slew."""

    def __init__(self, data, step, weak, lateral, impedance, scale):
        super().__init__(data, step, 'weaker_servo' if weak else 'input')
        require(self.ratio == -3. and self.carrier == 0., 'Require F03 moving belts')
        self.lateral = lateral
        self.m.opt.impratio = impedance
        self.scale = scale
        self.reset()

    def step(self, command):
        cmd = np.array(command, dtype=float)
        sides = cmd[4:]
        sides[:] = sides.mean() + self.scale * (sides - sides.mean())
        return super().step(cmd)


def response(command, rim, yaw, moment):
    """Resolve steady signed yaw equivalents per N m of applied drive moment."""
    require(np.isfinite([command, rim, yaw, moment]).all() and abs(moment) > 1e-9,
            'Missing or unexcited turn')
    rates = np.array([command - rim, rim - yaw, yaw]) / moment
    require(np.all(np.isfinite(rates) & (rates > 0)), 'Inconsistent turn direction or losses')
    return dict(drive=float(rates[0]), longitudinal=float(rates[1]), lateral=float(rates[2]))


def predict(command, drive_fit, tire_fit):
    """Combine the selected drive and tire responses without using holdout outputs."""
    drive = drive_fit['drive']
    longitudinal, lateral = tire_fit['longitudinal'], tire_fit['lateral']
    require(np.isfinite([drive, longitudinal, lateral, command]).all()
            and min(drive, longitudinal, lateral) > 0 and command != 0., 'Invalid turn fit')
    moment = command / (drive + longitudinal + lateral)
    return dict(moment_Nm=moment, rim_rad_s=moment*(longitudinal+lateral),
                yaw_rad_s=moment*lateral)


def measure(sim, rows, direction, dimensions):
    """Compare shaft-based estimates against four contact wrenches and slip velocities."""
    track, length = dimensions

    def slip(axis):
        values = np.array([[row[f'{axis}_slip_m_s_{wheel}'] for wheel in NAMES]
                           for row in rows[START:END]], dtype=float)
        require(values.shape == (END-START, 4) and np.isfinite(values).all(), 'Missing slip sample')
        return values

    # Tire velocities relative to the floor. Positive rolling excess gives
    # negative forward contact velocity. Common lateral translation cancels.
    longitudinal = -delta(slip('long')) / track
    lateral = float(np.mean(slip('lat') @ [.5, .5, -.5, -.5])) / length

    trial = evaluate(sim, rows, direction)
    w = trial['window']
    require(w is not None, f"Trial interrupted at {trial['veto_s']} s")
    command = w['mapped_delta_m_s'] / track
    rim = w['shaft_delta_m_s'] / track
    yaw = w['actual_rad_s']
    require(abs(command - sim.scale*w['desired_rad_s']) < 1e-7,
            'Post-slew command differs from expected plateau')
    # delta is the right-side mean minus the left-side mean. Two wheels per
    # side cancel the 1/2 in the moment arm. Keep signs through the -3 ratio.
    torque = np.asarray(sim.motor)[:, 2]
    moment = sim.ratio * track * delta(torque) / RADIUS
    output = dict(command_rad_s=command, moment_Nm=moment, rim_rad_s=rim, yaw_rad_s=yaw,
                  input_torque_abs_Nm=w['mean_abs_input_torque_Nm'],
                  peak_use=w['peak_contact_use'], min_normal_N=w['min_load_N'])
    if w['peak_contact_use'] >= .999:
        return dict(**output, excluded='contact at friction limit')

    fit = response(command, rim, yaw, moment)
    errors = dict(forward_moment=abs(w['drive_yaw_Nm']/moment-1),
                  lateral_moment=abs(-w['lateral_yaw_Nm']/moment-1),
                  longitudinal_slip=abs(longitudinal/(rim-yaw)-1),
                  lateral_slip=abs(lateral/yaw-1))
    require(np.isfinite(list(errors.values())).all() and max(errors.values()) < .01,
            'Steady balance differs from contact measurements by 1% or more')
    return dict(**output, contact_fractional_error=errors, response_rad_s_per_Nm=fit)


def report(path):
    data = corner_data(path, 'belt', mate_range=True)
    dimensions, lib = geometry(), compile_host()
    runs, fits = [], {}
    cases = [('reference', False, .70, 1), ('weaker', True, .70, 1),
             ('scrub', False, .85, 1), ('combined', True, .85, 1),
             ('impedance', False, .70, 4), ('sliding', False, .07, 1)]
    for step in (.0005, .001):
        for name, weak, lateral, impedance in cases:
            for direction, scale in [(1, 1.), (-1, 1.), (-1, .75)]:
                sim = Turn(data, step, weak, lateral, impedance, scale)
                rows = trace(lib, step, direction, 'elliptic', probe=lambda *_: sim)
                r = measure(sim, rows, direction, dimensions)
                r.update(case=name, step_ms=1000*step, direction=direction, scale=scale,
                         lateral_mu=lateral, impedance=impedance, weaker=weak)
                runs.append(r)
                if name == 'sliding':
                    require('excluded' in r, 'Sliding control did not reach saturation')
                    continue
                require('excluded' not in r, 'Unexpected contact saturation')
                if name == 'impedance':
                    r['role'] = 'compliance control'
                    continue
                # Freeze three independent left turns at one time step only.
                if step == .0005 and direction == 1 and name != 'combined':
                    r['role'] = 'fit'
                    fits[name] = r['response_rad_s_per_Nm']
                    continue
                r['role'] = 'holdout'
                p = predict(r['command_rad_s'], fits['weaker' if weak else 'reference'],
                            fits['scrub' if name in ('scrub', 'combined') else 'reference'])
                r['predicted'] = p
                r['fractional_error'] = {k: abs(v/r[k]-1) for k, v in p.items()}
    checks = [r for r in runs if 'predicted' in r]
    return dict(sha256=data[2], track_m=dimensions[0], wheelbase_m=dimensions[1],
                radius_m=RADIUS, window_s=[1, 2], holdouts=len(checks),
                peak_holdout_fractional_error={k: max(r['fractional_error'][k] for r in checks)
                                              for k in checks[0]['predicted']}, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.archive), indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, BadZipFile, ParseError, RuntimeError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
