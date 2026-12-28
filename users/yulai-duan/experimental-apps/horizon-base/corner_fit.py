"""Estimate one corner's signed wheel coupling and axle travel from paired poses.

Run python -B corner_fit.py results/FL.csv --template FL, fill the CSV with
unwrapped angles (deg) and axle heights (mm), then omit --template FL for JSON.
Standard library only. Offline linear fit, no drive access or hardware limits.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import fmean

HEADER = ['corner', 'pose', 'approach', 'hip_deg', 'drive_deg', 'wheel_deg', 'axle_z_mm']
CORNERS = ('FL', 'FR', 'RL', 'RR')
POSES = ('reference', 'hip_a', 'hip_b', 'drive_a', 'drive_b')
DIRECTIONS = ('out', 'return')


def template(path, corner):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        for pose in POSES:
            for approach in DIRECTIONS:
                writer.writerow([corner, pose, approach, '', '', '', ''])


def read_pairs(stream):
    rows = csv.reader(stream, strict=True)
    if next(rows, None) != HEADER:
        raise ValueError('Expected header ' + ','.join(HEADER))
    pairs = {}
    corner = None
    for line, row in enumerate(rows, start=2):
        if len(row) != len(HEADER):
            raise ValueError(f'Row {line} must contain {len(HEADER)} columns')
        name, pose, approach, *values = (v.strip() for v in row)
        if name not in CORNERS or (corner and name != corner):
            raise ValueError(f'Row {line} must match a single FL, FR, RL or RR corner')
        corner = name
        if not pose or approach not in DIRECTIONS:
            raise ValueError(f'Row {line} needs a pose and out or return')
        pair = pairs.setdefault(pose, {})
        if approach in pair:
            raise ValueError(f'Row {line} repeats {pose} {approach}')
        try:
            data = tuple(map(float, values))
        except ValueError:
            raise ValueError(f'Row {line} needs all four measured numbers') from None
        if not all(map(math.isfinite, data)):
            raise ValueError(f'Row {line} contains a nonfinite measurement')
        pair[approach] = data
    if len(pairs) < 4 or 'reference' not in pairs:
        raise ValueError('Supply at least four poses including reference')
    if any(len(pair) != 2 for pair in pairs.values()):
        raise ValueError('Each pose needs both out and return readings')
    return corner, pairs


def fit(stream):
    corner, pairs = read_pairs(stream)
    means = [tuple(map(fmean, zip(*p.values()))) for p in pairs.values()]
    hip, drive, wheel, axle = zip(*means)
    if len(set(zip(hip, drive))) < 4:
        raise ValueError('Measure four distinct hip and drive combinations')

    # Fit the midpoint of the two approaches so return error remains observable.
    def normalized(values, column):
        span = max(values) - min(values)
        mismatch = max(abs(p['out'][column] - p['return'][column]) for p in pairs.values())
        if span <= 5 * mismatch:
            raise ValueError(f'Insufficient {HEADER[column+3]} span relative to return mismatch')
        center = fmean(values)
        norm = math.hypot(*(v - center for v in values))
        return [(v - center) / norm for v in values], norm, span

    x, nx, hip_span = normalized(hip, 0)
    y, ny, drive_span = normalized(drive, 1)
    corr = math.fsum(a*b for a, b in zip(x, y))
    if abs(corr) >= .98:
        raise ValueError('Hip and drive angles vary together. Vary each independently.')
    w0 = fmean(wheel)
    wx, wy = (math.fsum((w-w0)*v for w, v in zip(wheel, axis)) for axis in (x, y))
    c1 = (wx - corr*wy) / (1-corr*corr) / nx
    c2 = (wy - corr*wx) / (1-corr*corr) / ny
    offset = w0 - c1*fmean(hip) - c2*fmean(drive)

    def residual(row):
        h, d, w, _ = row
        return w - (offset + c1*h + c2*d)

    errors = [residual(row) for p in pairs.values() for row in p.values()]
    reference = fmean(row[3] for row in pairs['reference'].values())
    poses = {}
    for (name, p), mean in zip(pairs.items(), means):
        poses[name] = dict(zip(HEADER[3:], mean),
                           axle_from_reference_mm=mean[3] - reference,
                           axle_return_mm=p['return'][3] - p['out'][3],
                           wheel_return_residual_deg=residual(p['return']) - residual(p['out']))
    warnings = []
    if max(wheel) == min(wheel):
        warnings.append('No change in mean wheel angle across poses')
    if max(axle) == min(axle):
        warnings.append('No change in mean axle height across poses')
    return dict(corner=corner, wheel_per_hip=c1, wheel_per_drive=c2, wheel_offset_deg=offset,
                hip_span_deg=hip_span, drive_span_deg=drive_span, input_correlation=corr,
                wheel_rms_deg=math.hypot(*errors)/math.sqrt(len(errors)),
                wheel_peak_abs_deg=max(map(abs, errors)), axle_travel_mm=max(axle)-min(axle),
                warnings=warnings, poses=poses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--template', choices=CORNERS, help='Create a new blank CSV and exit')
    args = parser.parse_args()
    try:
        if args.template:
            template(args.csv, args.template)
            return
        with args.csv.open(newline='', encoding='utf-8-sig') as stream:
            print(json.dumps(fit(stream), indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
