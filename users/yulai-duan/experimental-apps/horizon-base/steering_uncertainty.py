"""Run python -B steering_uncertainty.py --help to screen V4 instrument errors.

Use seven simulated steady turns. Print JSON bounds for errors in mm/s, N,
rad/s, mm and N m. No drive access, sensor specifications or robot calibration.
"""
import argparse
import json
import math

import numpy as np

from steering_bench import DT, NAMES, analyze, channels, example, read


FIT = ('left25', 'left50', 'left100')
CONTACT, DRIVE = 'right75_stiffer_contact', 'right75_lower_gain'
CHECK = ('right100', 'right75', CONTACT, DRIVE)


def prepare(rows):
    """Require the supported simulation experiment including its command mirror."""
    rows = list(rows)
    nominal = analyze(rows)
    identity, runs = read(rows)
    if (identity != ('simulated', 'V4') or set(runs) != set(FIT + CHECK)
            or any(part != ('fit' if r in FIT else 'check') for r, (part, _) in runs.items())
            or 'left100' not in nominal['command_mirrors']['right100']):
        raise ValueError('Need the seven V4 runs with the independent full mirror')
    if any(nominal[axle]['runs']['right75']['target_coverage'] != 'interpolation'
           for axle in ('front', 'rear')):
        raise ValueError('Need the intermediate holdout inside the fitted demand range')
    for name in CHECK[1:]:
        if not np.allclose(runs[name][1][:, :, 5].mean(axis=0),
                           runs['right75'][1][:, :, 5].mean(axis=0), rtol=1e-6, atol=1e-12):
            raise ValueError('Mismatched intermediate commands')
    # The timing sensitivity below is exactly one sample on the V4 clock.
    ticks = {name: [] for name in runs}
    for row in rows:
        if row[5] == NAMES[0]:
            ticks[row[2]].append(int(row[4]))
    if any(len(t) != 200 or not np.all(np.diff(t) == round(1e6*DT)) for t in ticks.values()):
        raise ValueError('Require complete 200 Hz plateaus')
    return {axle: {r: dict(channels(x[:, j:j+2]), radius=x[:, j:j+2, 3])
                   for r, (_, x) in runs.items()} for axle, j in [('front', 0), ('rear', 2)]}


def interval(samples, changed, error, load_error, radius_mm=0.):
    """Enclose through-origin slopes and held-out mean absolute residuals.

    The aggregate numerator and denominator intervals are independent outer
    bounds, even when a single shared sensor offset affects all observations.
    """
    if changed not in (CONTACT, DRIVE) or not all(
            math.isfinite(z) and z >= 0 for z in (error, load_error, radius_mm)):
        raise ValueError('Expected a known channel and nonnegative finite error bounds')
    data = {}
    for name, s in samples.items():
        if changed == CONTACT:
            x, y, dx = 1000*s['slip_m_s'], s['resisting_N'], error
        else:
            r, dr = s['radius'], radius_mm/1000
            if (r <= dr).any():
                raise ValueError('Loaded radius must remain positive')
            x, y = s['error_rad_s'], s['drive_Nm']
            dx = error + np.abs(s['target_m_s'])*dr/(r*(r-dr))
        # Flip both signs together to center the nominal predictor at |x|.
        sign = np.where(x < 0, -1., 1.)
        data[name] = (abs(x)-dx, abs(x)+dx, sign*y-load_error, sign*y+load_error)

    numerator = np.zeros(2)
    denominator = np.zeros(2)
    levels = []
    for name in FIT:
        a, b, c, d = data[name]
        products = np.stack((a*c, a*d, b*c, b*d))
        numerator += products.min(axis=0).mean(), products.max(axis=0).mean()
        denominator += np.mean(np.maximum(a, 0)**2), np.mean(b**2)
        levels.append((np.maximum(a, 0).mean(), b.mean()))
    if (denominator[0] <= 0 or numerator[0] <= 0 or
            max(v[0] for v in levels) <= min(v[1] for v in levels)
            or any(np.all(data[name][0] <= 0) for name in CHECK)):
        return dict(separated=False, reason='Unresolved excitation or slope')
    low, high = numerator[0]/denominator[1], numerator[1]/denominator[0]
    bounds = {}
    for name in CHECK:
        a, b, c, d = data[name]
        left, right = np.minimum(a*low, a*high)-d, b*high-c
        bounds[name] = [float(np.maximum(np.maximum(left, -right), 0).mean()),
                        float(np.maximum(abs(left), abs(right)).mean())]
    gap = bounds[changed][0] - max(v[1] for r, v in bounds.items() if r != changed)
    return dict(slope=[float(low), float(high)], mae=bounds, gap=gap, separated=gap > 0)


def limit(samples, changed, load_error, radius_mm=0.):
    """Bracket loss of strict separation for either axle at fixed other errors."""
    def works(x):
        return all(interval(s, changed, x, load_error, radius_mm)['separated']
                   for s in samples.values())
    if not works(0.):
        return None
    lo, hi = 0., 1.
    while works(hi):
        hi *= 2
    for _ in range(24):
        mid = (lo+hi)/2
        if works(mid):
            lo = mid
        else:
            hi = mid
    return dict(separated=lo, unresolved=hi)


def skew(rows):
    """Offset force and torque relative to velocity by one sample within each run."""
    def scored(lag):
        shifted = []
        for name in FIT+CHECK:
            run = sorted([row for row in rows if row[2] == name], key=lambda row: (row[4], row[5]))
            for i in range(4, len(run)-4):
                row, other = list(run[i]), run[i+4*lag]
                row[7], row[12] = other[7], other[12]
                shifted.append(row)
        return analyze(shifted)
    center = scored(0)
    shifted = [scored(offset) for offset in (-1, 1)]
    return {metric: max(abs(report[axle]['runs'][run][metric]-center[axle]['runs'][run][metric])
                        for run in CHECK for report in shifted for axle in ('front', 'rear'))
            for metric in ('force_mae_N', 'torque_mae_Nm')}


def study(rows, *, slip_mm_s, force_N, spin_rad_s, torque_Nm, radius_mm):
    rows = list(rows)
    samples = prepare(rows)
    return dict(source='simulated V4', absolute_errors=dict(slip_mm_s=slip_mm_s, force_N=force_N,
                spin_rad_s=spin_rad_s, torque_Nm=torque_Nm, radius_mm=radius_mm),
                lateral={k: interval(s, CONTACT, slip_mm_s, force_N) for k, s in samples.items()},
                drive={k: interval(s, DRIVE, spin_rad_s, torque_Nm, radius_mm) for k, s in samples.items()},
                slip_limit_mm_s=limit(samples, CONTACT, force_N),
                spin_limit_rad_s=limit(samples, DRIVE, torque_Nm, radius_mm),
                max_mae_change_at_5ms=skew(rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    for arg, val in [('slip_mm_s', .1), ('force_N', 1.), ('spin_rad_s', .01),
                     ('torque_Nm', .1), ('radius_mm', .5)]:
        parser.add_argument('--'+arg.lower().replace('_', '-'), dest=arg, type=float,
                            default=val, help='Illustrative absolute error bound for '+arg)
    args = parser.parse_args()
    print(json.dumps(study(example(), **vars(args)), indent=2, allow_nan=False))
