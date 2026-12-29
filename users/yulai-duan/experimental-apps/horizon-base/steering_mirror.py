"""Run python -B steering_mirror.py --help for paired F03 steering diagnostics.

Read two steady CSV plateaus (us, m, N, N m, rad, rad/s, m/s) or replay
a V127 Dynamic ZIP. Emit JSON with local shaft slopes, signed offsets,
independent slip checks and axle loads. Assumes ideal -3 moving belts,
parallel wheels and synchronized channels. No control or hardware I/O.
"""
import argparse
import csv
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np

from cad.assembly_import import require
from cad.f03_balance import Turn, measure, response
from cad.f03_trials import corner_data
from drive_probe import DT, NAMES, compile_host, trace
from sim.plant import RADIUS
from steering_budget import END, START, geometry


CHANNELS = ('radius_m', 'target_rad_s', 'shaft_rad_s', 'shaft_Nm',
            'normal_N', 'long_slip_m_s', 'lat_slip_m_s')
HEADER = ('source', 'setup', 'turn', 'time_us', 'valid', 'clipped', 'saturated',
          'heading_rad', 'track_m', 'wheelbase_m') + tuple(
              f'{key}_{wheel}' for key in CHANNELS for wheel in NAMES)
G = -3.  # signed F03 input / wheel ratio, zero carrier term


def read(rows):
    runs = {'left': [], 'right': []}
    times = {key: [] for key in runs}
    identity = None
    for row in rows:
        require(len(row) == len(HEADER), 'Incomplete or extra columns')
        source, setup, turn, stamp, *values = row
        require(source in ('simulated', 'measured') and setup.strip() and turn in runs,
                'Expected source, setup and left/right turn')
        identity = identity or (source, setup)
        require(identity == (source, setup), 'Mixed source or setup')
        t = int(stamp)
        require(str(t) == str(stamp) and t >= 0 and (
            not times[turn] or t - times[turn][-1] == round(DT*1e6)), 'Expected 200 Hz clock')
        times[turn].append(t)
        runs[turn].append(list(map(float, values)))
    require(all(len(v) == END-START for v in runs.values()), 'Need two full one-second plateaus')
    x = np.array([runs['left'], runs['right']])
    require(np.isfinite(x).all() and np.all(x[:, :, :3] == [1, 0, 0]),
            'Invalid, clipped, saturated or nonfinite record')
    dimensions = x[:, :, 4:6]
    signals = x[:, :, 6:].reshape(2, END-START, len(CHANNELS), 4)
    require(np.all(dimensions == dimensions[0, 0]) and np.all(dimensions > 0)
            and np.all(signals[:, :, 0] == signals[0, 0, 0]) and np.all(signals[:, :, 0] > 0)
            and np.all(signals[:, :, 4] > 0), 'Check geometry, loaded radii and support')
    yaw = np.diff(np.unwrap(x[:, :, 3], axis=1), axis=1).mean(axis=1) / DT
    return identity, dimensions[0, 0], yaw, signals


def analyze(rows, speed_bound, torque_bound, slip_limit, axle_limit):
    """Bound each mean by its stated absolute error. Targets treated as exact."""
    limits = [speed_bound, torque_bound, slip_limit, axle_limit]
    require(np.isfinite(limits).all() and min(limits) >= 0, 'Require finite nonnegative bounds')
    (source, setup), (track, length), yaw, signals = read(rows)
    radius, target, speed, torque, load, forward, lateral = signals.mean(axis=1).transpose(1, 0, 2)
    require(np.allclose(signals[:, :, 1], target[:, None], atol=1e-9, rtol=1e-7),
            'Post-slew targets must be constant')
    cmd = target * radius / G
    require(np.all(cmd[0, 1::2] > cmd[0, ::2]) and
            np.allclose(cmd[0], cmd[1, [1, 0, 3, 2]], atol=1e-9, rtol=1e-6),
            'Require mirrored rim targets on both axles')

    def odd(values):
        return (values[0] - values[1])/2

    # Difference each physical channel across turns BEFORE taking ratios.
    # Fixed offsets drop out. Non-common errors remain within the input bounds.
    error = target - speed
    e, t = odd(error), odd(torque)
    require(np.all(abs(e) > speed_bound) and np.all(abs(t) > torque_bound)
            and np.all(e*t > 0), 'Unresolved or reversed shaft response')
    gain = t/e
    low = (abs(t) - torque_bound)/(abs(e) + speed_bound)
    high = (abs(t) + torque_bound)/(abs(e) - speed_bound)
    intercept = torque.mean(axis=0) - gain*error.mean(axis=0)

    sides = np.array([-.5, .5, -.5, .5])
    command = cmd @ sides / track
    rim = (speed * radius / G) @ sides / track
    moment = G * track * ((torque / radius) @ sides)
    require(np.all(moment * [1, -1] > 0), 'Check signed input torque')
    rates = response(odd(command), odd(rim), odd(yaw), odd(moment))
    # Two direct contact velocity checks independent of shaft and heading.
    # Keep both axles and both sides separate to expose opposing errors.
    ground = speed * radius / G + forward
    longitudinal_error = (ground[:, 1::2] - ground[:, ::2]) / track - yaw[:, None]
    lateral_error = yaw[:, None] - (lateral[:, :2] - lateral[:, 2:]) / length
    axles = load.reshape(2, 2, 2).sum(axis=2)
    axle_change = axles[0] - axles[1]
    residual = np.hstack((longitudinal_error, lateral_error))
    paired_error = odd(residual)
    paired_ok = max(abs(paired_error)) <= slip_limit and max(abs(axle_change)) <= axle_limit
    return dict(source=source, setup=setup, wheel_order=list(NAMES),
                speed_bound_rad_s=speed_bound, torque_bound_Nm=torque_bound,
                slip_limit_rad_s=slip_limit, axle_limit_N=axle_limit,
                yaw_left_right_rad_s=yaw.tolist(), odd_yaw_rad_s=odd(yaw),
                even_yaw_rad_s=yaw.mean(), odd_moment_Nm=odd(moment),
                even_moment_Nm=moment.mean(), axle_left_minus_right_N=axle_change.tolist(),
                longitudinal_residual_rad_s=longitudinal_error.tolist(),
                lateral_residual_rad_s=lateral_error.tolist(),
                odd_slip_residual_rad_s=paired_error.tolist(),
                individual_slip_consistent=bool(np.max(abs(residual)) <= slip_limit),
                paired_consistent=bool(paired_ok),
                apparent_intercept_Nm=intercept.tolist(),
                slope_Nm_s_rad=gain.tolist() if paired_ok else None,
                slope_bounds_Nm_s_rad=np.stack((low, high), axis=1).tolist() if paired_ok else None,
                response_rad_s_per_Nm=rates if paired_ok else None)


def example_rows(data, lib, weak, lateral, bias, scale=1.):
    """Inject fixed readout offsets after simulation. Do not alter the control loop."""
    for sign, turn in [(1, 'left'), (-1, 'right')]:
        sim = Turn(data, .001, weak, lateral, 1, scale)
        rows = trace(lib, .001, sign, 'elliptic', probe=lambda *_: sim)
        dimensions = geometry()
        result = measure(sim, rows, sign, dimensions)
        require('excluded' not in result, 'Saturated replay')
        for row, (target, speed, torque) in zip(rows[START:END], sim.motor, strict=True):
            time = row['time_s']
            yield ('simulated', 'F03', turn, round(time*1e6), row['valid'], row['wheel_clips'],
                   0, row['yaw_rad'] + bias*.002*time, *dimensions, *([RADIUS]*4), *target,
                   *(speed + bias*np.array([.02, 0., .02, 0.])),
                   *(torque + bias*np.array([.10, 0., .10, 0.])),
                   *(row[f'{k}_{w}'] for k in ('load_N', 'long_slip_m_s', 'lat_slip_m_s')
                     for w in NAMES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--header', action='store_true')
    mode.add_argument('--csv', type=Path)
    mode.add_argument('--example', type=Path)
    parser.add_argument('--scale', type=float, choices=(.6, 1.), default=1.,
                        help='simulation only, post-mixer turn scale for an independent pair')
    parser.add_argument('--bounds', nargs=4, type=float,
                        metavar=('SPEED_RAD_S', 'TORQUE_NM', 'SLIP_RAD_S', 'AXLE_N'))
    args = parser.parse_args()
    if args.scale != 1. and not args.example:
        parser.error('--scale applies to --example only')
    if args.header:
        print(','.join(HEADER))
        return 0
    try:
        if args.csv:
            require(args.bounds is not None, 'Supply --bounds for CSV records')
            with args.csv.open(newline='') as stream:
                reader = csv.reader(stream, strict=True)
                require(tuple(next(reader, [])) == HEADER, 'Wrong CSV header')
                report = analyze(reader, *args.bounds)
        else:
            data = corner_data(args.example, 'belt', mate_range=True)
            lib = compile_host()
            report = {'source': 'simulated', 'sha256': data[2], 'turn_scale': args.scale, 'cases': {}}
            for name, weak, lateral, bias in [('reference', False, .70, 0),
                                              ('offset', False, .70, 1),
                                              ('weaker', True, .70, 1),
                                              ('scrub', False, .85, 1),
                                              ('combined', True, .85, 1)]:
                rows = example_rows(data, lib, weak, lateral, bias, args.scale)
                report['cases'][name] = analyze(rows, *(args.bounds or [.02, .10, .0001, 1.]))
        print(json.dumps(report, indent=2, allow_nan=False))
        results = report['cases'].values() if args.example else [report]
        return 0 if all(r['paired_consistent'] for r in results) else 1
    except (ValueError, csv.Error, KeyError, OSError, BadZipFile, ParseError, RuntimeError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
