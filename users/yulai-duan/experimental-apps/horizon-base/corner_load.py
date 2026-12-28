"""Separate tire and linkage compliance from one corner's static measurements.

Run python -B corner_load.py results/FL-load.csv --template FL to create a sheet.
After filling, run python -B corner_load.py results/FL-load.csv for JSON.
Inputs are settled vertical loads (N) and lengths (mm). The local linear fit
is a diagnostic, not a spring torque map or a command. No hardware I/O.
"""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from corner_fit import CORNERS

HEADER = ('corner', 'setup', 'cycle', 'direction', 'load_N',
          'hip_to_axle_mm', 'hip_to_plate_mm')
PASSES = tuple((cycle, direction) for cycle in ('fit', 'repeat')
               for direction in ('load', 'unload'))
LENGTHS = ('hip_to_axle', 'loaded_radius', 'hip_to_plate')


def template(path, corner):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', newline='', encoding='utf-8') as f:
        rows = csv.writer(f)
        rows.writerow(HEADER)
        for cycle, direction in PASSES:
            for _ in range(5):
                rows.writerow([corner, '', cycle, direction, '', '', ''])


def read(stream):
    rows = csv.reader(stream, strict=True)
    if tuple(next(rows, ())) != HEADER:
        raise ValueError('Expected ' + ','.join(HEADER))
    groups = {key: [] for key in PASSES}
    identity = None
    last = None
    for line, row in enumerate(rows, 2):
        if len(row) != len(HEADER):
            raise ValueError(f'Row {line} needs {len(HEADER)} fields')
        corner, setup, cycle, direction, *values = (v.strip() for v in row)
        if (corner not in CORNERS or not setup or
                (identity is not None and identity != (corner, setup))):
            raise ValueError(f'Row {line} must identify one unchanged corner and setup')
        identity = corner, setup
        key = cycle, direction
        if key not in groups or (last != key and groups[key]):
            raise ValueError(f'Row {line} must belong to a single continuous pass')
        last = key
        force, axle, plate = map(float, values)
        if not (all(map(math.isfinite, (force, axle, plate))) and
                force >= 0 and 0 < axle < plate):
            raise ValueError(f'Row {line} needs finite load >= 0 and 0 < axle < plate')
        groups[key].append((force, axle, plate - axle, plate))

    for key, samples in groups.items():
        if len(samples) < 3:
            raise ValueError(f'{key} needs at least three distinct loads')
        a = np.array(samples)
        if key[1] == 'unload':
            a = a[::-1]
        if not np.all(np.diff(a[:, 0]) > 0):
            raise ValueError(f'{key} must change load strictly in its marked direction')
        groups[key] = a
    return identity, groups


def analyze(stream):
    """Fit length versus force by direction. Never refit to the repeat cycle."""
    (corner, setup), groups = read(stream)
    low = max(a[0, 0] for a in groups.values())
    high = min(a[-1, 0] for a in groups.values())
    if low >= high:
        raise ValueError('No common load interval across all four passes')
    ref = (low + high) / 2
    result = {}
    warnings = []
    for col, label in enumerate(LENGTHS, 1):
        curves = {}
        for direction in ('load', 'unload'):
            train, check = (groups[cycle, direction] for cycle in ('fit', 'repeat'))
            if check[0, 0] < train[0, 0] or check[-1, 0] > train[-1, 0]:
                raise ValueError('Repeat loads must stay inside the corresponding fit span')
            x = train[:, 0] - ref
            slope, intercept = np.linalg.lstsq(
                np.column_stack([x, np.ones_like(x)]), train[:, col], rcond=None)[0]
            train_err = train[:, col] - (intercept + slope * x)
            err = check[:, col] - (intercept + slope * (check[:, 0] - ref))
            if slope >= 0 or train[0, col] <= train[-1, col]:
                warnings.append(f'{label} {direction} has no resolved net compression')
                stiffness = None
            else:
                stiffness = -1.0 / slope
            curves[direction] = dict(
                fit_range_N=[train[0, 0], train[-1, 0]], length_at_reference_mm=intercept,
                compression_mm_per_N=-slope, effective_N_per_mm=stiffness,
                fit_rmse_mm=math.sqrt(np.mean(train_err**2)),
                repeat_rmse_mm=math.sqrt(np.mean(err**2)),
                repeat_peak_abs_mm=np.max(abs(err)))
        gap = curves['unload']['length_at_reference_mm'] - curves['load']['length_at_reference_mm']
        result[label] = dict(**curves, unload_minus_load_mm=gap)
    return dict(corner=corner, setup=setup, common_load_N=[low, high],
                reference_N=ref, lengths=result, warnings=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--template', choices=CORNERS, help='Create a blank measurement sheet')
    args = parser.parse_args()
    try:
        if args.template:
            template(args.csv, args.template)
            return
        with args.csv.open(newline='', encoding='utf-8-sig') as stream:
            print(json.dumps(analyze(stream), allow_nan=False, indent=2))
    except (OSError, ValueError, csv.Error, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
