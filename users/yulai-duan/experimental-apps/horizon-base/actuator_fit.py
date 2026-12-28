"""Offline constant-speed shaft drag fit using measured speed (rad/s) and torque (N m).

python -B actuator_fit.py results/drag.csv --template shaft_ID creates a blank CSV.
Fill two independent runs and omit --template shaft_ID for JSON coefficients and
repeat errors. No drive access, motion, calibration writes or dynamic inference.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

HEADER = ['shaft', 'run_id', 'split', 'level', 'direction', 'omega_rad_s', 'torque_Nm']
SPLITS = ('fit', 'repeat')
DIRECTIONS = {'positive': 1, 'negative': -1}


def template(path, shaft):
    if not shaft.strip():
        raise ValueError('Name the measured shaft')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        for split in SPLITS:
            for level in ('A', 'B', 'C'):
                for direction in DIRECTIONS:
                    writer.writerow([shaft, '', split, level, direction, '', ''])


def read_runs(stream):
    rows = csv.reader(stream, strict=True)
    if next(rows, None) != HEADER:
        raise ValueError('Expected ' + ','.join(HEADER))
    records = {split: {} for split in SPLITS}
    ids = {}
    shaft = None
    for line, row in enumerate(rows, start=2):
        if len(row) != len(HEADER) or not all(v.strip() for v in row):
            raise ValueError(f'Row {line} needs every field')
        name, run, split, level, direction, speed, torque = (v.strip() for v in row)
        if split not in records or direction not in DIRECTIONS:
            raise ValueError(f'Invalid split or direction in row {line}')
        if (shaft is not None and name != shaft) or ids.setdefault(split, run) != run:
            raise ValueError('Use a single shaft and one run ID per split')
        shaft = name
        key = level, direction
        if key in records[split]:
            raise ValueError(f'Duplicate {split} {level} {direction}')
        omega, effort = float(speed), float(torque)
        if not np.isfinite([omega, effort]).all() or omega * DIRECTIONS[direction] <= 0:
            raise ValueError(f'Row {line} requires finite measured values and signed moving speed')
        records[split][key] = (omega, effort)
    if len(set(ids.values())) != 2:
        raise ValueError('Use two different runs for fit and independent repeat')
    levels = {level for level, _ in records['fit']}
    keys = [(level, d) for level in sorted(levels) for d in DIRECTIONS]
    if len(levels) < 3 or any(set(r) != set(keys) for r in records.values()):
        raise ValueError('Repeat at least three matched speed levels in both directions')
    return shaft, ids, {s: np.array([r[k] for k in keys]) for s, r in records.items()}


def fit(stream):
    shaft, ids, records = read_runs(stream)
    matrices = {}
    for split, rows in records.items():
        speed = rows[:, 0]
        for sign in DIRECTIONS.values():
            if np.unique(speed[speed * sign > 0]).size < 3:
                raise ValueError('Need three distinct moving speeds per direction in both runs')
        matrices[split] = np.column_stack((np.sign(speed), speed, np.ones(len(speed))))

    # Normalize the speed column to make the conditioning check independent of units.
    x = matrices['fit'].copy()
    scale = np.max(abs(x[:, 1]))
    x[:, 1] /= scale
    condition = float(np.linalg.cond(x))
    if condition > 50:
        raise ValueError('Insufficient speed spread to separate Coulomb and viscous drag')
    coeff = np.linalg.lstsq(x, records['fit'][:, 1], rcond=None)[0]
    coeff[1] /= scale
    coulomb, viscous, offset = coeff
    scores = {}
    for split, rows in records.items():
        errors = rows[:, 1] - matrices[split] @ coeff
        scores[split] = dict(run_id=ids[split], count=len(errors),
                             rms_Nm=float(np.sqrt(np.mean(errors**2))),
                             peak_abs_Nm=float(np.max(abs(errors))),
                             bias_Nm=float(errors.mean()))
    warnings = []
    if min(coulomb, viscous) < -1e-10:
        warnings.append('Negative drag coefficient. Recheck sign, tare, loads and model.')
    speed_error = abs(records['fit'][:, 0] - records['repeat'][:, 0])
    for sign in DIRECTIONS.values():
        fit_speed = records['fit'][:, 0]
        mask = fit_speed * sign > 0
        repeat_speed = records['repeat'][mask, 0]
        nearest = abs(repeat_speed[:, None] - fit_speed[mask]).min(axis=1)
        if np.any(speed_error[mask] > nearest):
            warnings.append('Repeat speed closer to another fit level. Verify labels and coverage.')
            break
    return dict(shaft=shaft, coulomb_Nm=float(coulomb), viscous_Nm_s_rad=float(viscous),
                offset_Nm=float(offset), scaled_condition=condition,
                max_paired_speed_difference_rad_s=float(max(speed_error)),
                scores=scores, warnings=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--template', metavar='SHAFT', help='Create a new blank CSV and exit')
    args = parser.parse_args()
    try:
        if args.template is not None:
            template(args.csv, args.template)
            return
        with args.csv.open(newline='', encoding='utf-8-sig') as stream:
            print(json.dumps(fit(stream), indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error, np.linalg.LinAlgError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
