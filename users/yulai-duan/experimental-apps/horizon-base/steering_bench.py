"""Analyze synchronized, steady, mirrored turns via python -B steering_bench.py --help.

Read CSV (µs, N, N m, m, m/s and rad/s) or generate an offline V4 example.
Print JSON for local velocity-error and lateral-slip slopes and prediction errors.
No drive I/O, automatic calibration, tire saturation fit or physical sign-off.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from drive_probe import DT, NAMES, RADIUS, compile_host, trace
from steering_load import END, START, LoadProbe


HEADER = ('source', 'setup', 'run', 'split', 'time_us', 'wheel',
          'normal_N', 'left_N', 'lateral_m_s', 'radius_m', 'spin_rad_s',
          'target_m_s', 'drive_Nm')


def read(rows):
    """One steady plateau per run. Reject mixed sources, clock gaps and split leakage."""
    runs = {}
    identity = None
    for raw in rows:
        if len(raw) != len(HEADER) or not all(str(x).strip() for x in raw):
            raise ValueError('Missing or extra column')
        source, setup, run, split, stamp, wheel, *numbers = raw
        if source not in ('measured', 'simulated') or split not in ('fit', 'check'):
            raise ValueError('Invalid source or split')
        if identity is None:
            identity = source, setup
        if identity != (source, setup):
            raise ValueError('Use one source and setup per study')
        role, frames = runs.setdefault(run, (split, {}))
        if role != split:
            raise ValueError('Run appears in both fit and holdout')
        t = int(stamp)
        if t < 0 or str(t) != str(stamp) or (frames and t < next(reversed(frames))):
            raise ValueError('Require increasing integer microseconds within each run')
        frame = frames.setdefault(t, {})
        if wheel not in NAMES or wheel in frame:
            raise ValueError('Invalid or repeated wheel')
        values = list(map(float, numbers))
        if not np.isfinite(values).all() or min(values[0], values[3]) <= 0:
            raise ValueError('Need finite samples, positive load and loaded radius')
        frame[wheel] = values
    result = {}
    for run, (split, frames) in runs.items():
        times = list(frames)
        if len(times) < 2 or len({b-a for a, b in zip(times, times[1:])}) != 1:
            raise ValueError('Require evenly spaced samples in each run')
        if any(len(frame) != 4 for frame in frames.values()):
            raise ValueError('Need all four wheels at every timestamp')
        x = np.array([[frame[name] for name in NAMES] for frame in frames.values()])
        # Interleave left/right on each axle. Fit left turns, check right turns.
        gap = x[:, 1::2, 5] - x[:, ::2, 5]
        if not np.all(gap > 0 if split == 'fit' else gap < 0):
            raise ValueError('Expected left fit and right check on both axles')
        result[run] = split, x
    if not any(s == 'check' for s, _ in result.values()) or sum(
            s == 'fit' for s, _ in result.values()) < 2:
        raise ValueError('Need two fit runs and a separate mirrored check')
    return identity, result


def channels(x):
    normal, force, slip, radius, spin, target, torque = x.transpose(2, 0, 1)
    rim = radius * spin
    return dict(load_N=normal, resisting_N=-force, slip_m_s=slip, drive_Nm=torque,
                error_rad_s=target/radius-spin, rim_m_s=rim, target_m_s=target)


def analyze(rows):
    """Equal weight per run, through-origin least squares for each axle and channel."""
    (source, setup), runs = read(rows)
    report = dict(source=source, setup=setup, samples_per_wheel={r: len(x) for r, (_, x) in runs.items()})
    target = {r: x[:, :, 5].mean(axis=0) for r, (_, x) in runs.items()}
    training = [r for r, (split, _) in runs.items() if split == 'fit']
    tol = dict(atol=1e-12, rtol=1e-6)
    # A mirror must swap both axle pairs from one run, not just reverse the gap.
    report['command_mirrors'] = {
        r: [ref for ref in training if np.allclose(target[r], target[ref][[1, 0, 3, 2]], **tol)]
        for r, (split, _) in runs.items() if split == 'check'}
    for axle, start in [('front', 0), ('rear', 2)]:
        samples = {r: channels(x[:, start:start+2]) for r, (_, x) in runs.items()}
        fit = [samples[r] for r in training]
        gaps = {r: abs(v[start+1]-v[start]) for r, v in target.items()}
        demands = [gaps[r] for r in training]
        if np.isclose(min(demands), max(demands), **tol):
            raise ValueError(f'{axle} requires distinct commanded differentials')
        axle_result = report[axle] = {}
        for key, variable, response in [('lateral_N_s_m', 'slip_m_s', 'resisting_N'),
                                        ('drive_Nm_s_rad', 'error_rad_s', 'drive_Nm')]:
            levels = [float(np.mean(np.abs(s[variable]))) for s in fit]
            if np.isclose(min(levels), max(levels), **tol):
                raise ValueError(f'{axle} requires distinct {variable} excitations')
            for r in report['command_mirrors']:
                values = samples[r][variable]
                # Catch numerical cancellation in target/radius - spin. A
                # sensor-specific noise floor still needs bench measurements.
                scale = np.max(np.abs(runs[r][1][:, start:start+2, 4])) if variable == 'error_rad_s' else 1.
                rms = np.sqrt(np.mean(values**2))
                if not np.isfinite(rms) or rms <= 32*np.finfo(float).eps*max(1., scale):
                    raise ValueError(f'{axle} holdout {r} has no {variable} excitation')
            slope = sum(np.mean(s[variable]*s[response]) for s in fit) / sum(
                np.mean(s[variable]**2) for s in fit)
            if not np.isfinite(slope) or slope <= 0:
                raise ValueError(f'Check sign and excitation for {axle} {variable}')
            axle_result[key] = float(slope)
        axle_result['fit_mean_load_N'] = float(np.mean([s['load_N'].mean() for s in fit]))
        axle_result['runs'] = {}
        for r, s in samples.items():
            def mean_abs(key):
                return float(np.mean(np.abs(s[key])))
            def residual(key, variable, response):
                return float(np.mean(np.abs(axle_result[key]*s[variable]-s[response])))
            def delta(key):
                return float(np.mean(s[key][:, 1]-s[key][:, 0]))
            coverage = 'fit'
            if runs[r][0] == 'check':
                if np.isclose(gaps[r], demands, **tol).any():
                    coverage = 'matched_magnitude'
                elif min(demands) < gaps[r] < max(demands):
                    coverage = 'interpolation'
                else:
                    coverage = 'extrapolation'
            axle_result['runs'][r] = dict(
                split=runs[r][0], target_coverage=coverage, load_N=float(s['load_N'].mean()),
                target_delta_m_s=delta('target_m_s'), rim_delta_m_s=delta('rim_m_s'),
                abs_slip_mm_s=1000*mean_abs('slip_m_s'), abs_lateral_N=mean_abs('resisting_N'),
                abs_drive_Nm=mean_abs('drive_Nm'),
                force_mae_N=residual('lateral_N_s_m', 'slip_m_s', 'resisting_N'),
                torque_mae_Nm=residual('drive_Nm_s_rad', 'error_rad_s', 'drive_Nm'))
    return report


class Fixture(LoadProbe):
    """Change only the scripted right-minus-left wheel speed before slew limiting."""

    def step(self, command):
        cmd = np.array(command, dtype=float)
        sides = cmd[4:]
        sides[:] = sides.mean() + self.scale*(sides-sides.mean())
        return super().step(cmd)


def simulated(lib, name, turn, *, ratio=1, gain=12):
    sim = Fixture(.0005, 'elliptic', lateral=.7, ratio=ratio)
    sim.scale = abs(turn)
    sim.p['drive_kv_Nm_s_rad'] = gain
    rows = trace(lib, .0005, np.sign(turn), 'elliptic', probe=lambda *_: sim)
    if sim.clips or any(not row['valid'] for row in rows[48:]):
        raise ValueError('Exclude clipped or interrupted turns')
    for i, load in zip(range(START, END), sim.load_samples, strict=True):
        row, previous = rows[i], rows[i-1]
        # Trace logs applied torque and post-slew target at the end of each tick.
        # The previous row aligns those values with the present observation.
        for wheel, values in zip(NAMES, load, strict=True):
            yield ('simulated', 'V4', name, 'fit' if turn > 0 else 'check', round(i*DT*1e6),
                   wheel, values[0], values[2], row['lat_slip_m_s_'+wheel], RADIUS,
                   row['obs_m_s_'+wheel]/RADIUS, previous['slew_m_s_'+wheel],
                   previous['applied_Nm_'+wheel])


def example():
    lib = compile_host()
    return [row for run, turn, ratio, gain in [
        ('left25', .25, 1, 12), ('left50', .5, 1, 12), ('left100', 1, 1, 12),
        ('right100', -1, 1, 12), ('right75', -.75, 1, 12),
        ('right75_stiffer_contact', -.75, 4, 12), ('right75_lower_gain', -.75, 1, 8)]
        for row in simulated(lib, run, turn, ratio=ratio, gain=gain)]


def load_csv(stream):
    rows = csv.reader(stream, strict=True)
    if next(rows, []) != list(HEADER):
        raise ValueError('Expected exact CSV header, see --template')
    return analyze(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--csv', type=Path, help='analyze synchronized measurements or simulation')
    mode.add_argument('--template', type=Path, help='create blank CSV with units in the header')
    mode.add_argument('--example', action='store_true', help='run seven simulated turns')
    args = parser.parse_args()
    if args.template:
        with args.template.open('x', newline='') as stream:
            csv.writer(stream).writerow(HEADER)
        return
    if args.csv:
        with args.csv.open(encoding='utf-8-sig', newline='') as stream:
            report = load_csv(stream)
    else:
        report = analyze(example())
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
