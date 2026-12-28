"""Compare independent first-corner load repeats across drive or spring settings.

Run python -B corner_validation.py --template results/runs.csv, complete that
index beside the load sheets, then pass results/runs.csv without --template.
Use --example after virtual_corner.py. Prints JSON in N, mm and N/mm. Static
diagnostics only, with no writes to calibration, controller or physical devices.
"""
import argparse
import csv
import io
import json
import math
from pathlib import Path

import numpy as np

import corner_load

HEADER = ('file', 'corner', 'setup', 'assembly', 'drive_mode', 'spring_setting',
          'fit_id', 'repeat_id', 'force_error_N', 'axle_error_mm', 'plate_error_mm')


def example():
    """Illustrative absolute reading errors, independent of the V4 model."""
    for name, drive, spring in (('reference', 'kp350', 'scale1'),
                                ('soft_servo', 'kp280', 'scale1'),
                                ('weak_support', 'kp350', 'scale0.9')):
        setup = 'simulated_' + name
        yield [setup + '.csv', 'FL', setup, 'V4', drive, spring,
               name + '_fit', name + '_repeat', '0.1', '0.05', '0.05']


def endpoints(samples, column, force_error, length_error):
    """Bound a secant stiffness using both end readings, even on a return pass."""
    span = samples[-1, 0] - samples[0, 0]
    shortening = samples[0, column] - samples[-1, column]
    bounds = None
    if span > 2 * force_error and shortening > 2 * length_error:
        bounds = [(span - 2 * force_error) / (shortening + 2 * length_error),
                  (span + 2 * force_error) / (shortening - 2 * length_error)]
    return dict(compression_mm=shortening, secant_N_per_mm=bounds)


def validate(folder, rows):
    """Use the first indexed setup as the reference. Never pool separate fits."""
    seen_runs, seen_setups = set(), set()
    reference = baseline = None
    reports = []
    for row in rows:
        if len(row) != len(HEADER) or not all(v.strip() for v in row):
            raise ValueError('Each row needs every field in ' + ','.join(HEADER))
        record = dict(zip(HEADER, (v.strip() for v in row)))
        path = folder / record['file']
        if path.name != record['file'] or path.suffix.lower() != '.csv':
            raise ValueError('Use a CSV filename beside the index')
        setup = record['setup']
        fit_id, repeat_id = record['fit_id'], record['repeat_id']
        if setup in seen_setups or fit_id == repeat_id or {fit_id, repeat_id} & seen_runs:
            raise ValueError('Each setup and each fit and repeat trace ID must be distinct')
        seen_runs.update((fit_id, repeat_id))
        seen_setups.add(setup)
        changed = None
        if reference is not None:
            if any(record[k] != baseline[k] for k in ('corner', 'assembly')):
                raise ValueError('Compare one corner of one assembly at a time')
            factors = [k for k in ('drive_mode', 'spring_setting') if record[k] != baseline[k]]
            if len(factors) != 1:
                raise ValueError('Change exactly one drive mode or spring setting from the reference')
            changed = factors[0]
        force, axle, plate = (float(record[k]) for k in HEADER[-3:])
        if not all(math.isfinite(e) and e > 0 for e in (force, axle, plate)):
            raise ValueError('Declare a finite positive absolute error bound for each instrument')
        data = path.read_text(encoding='utf-8-sig')
        identity, groups = corner_load.read(io.StringIO(data))
        if identity != (record['corner'], setup):
            raise ValueError(f'{path.name} disagrees with the indexed corner or setup')
        model = corner_load.analyze(io.StringIO(data))
        if reference is None:
            baseline, reference = record, model

        warnings = model['warnings']
        for direction in ('load', 'unload'):
            if np.array_equal(groups['fit', direction], groups['repeat', direction]):
                warnings.append(f'Identical {direction} passes, verify independent acquisition')
        outputs = {}
        errors = (axle, axle + plate, plate)  # radius = hip-to-plate minus hip-to-axle
        for col, (name, error) in enumerate(zip(corner_load.LENGTHS, errors), 1):
            outputs[name] = {}
            for direction in ('load', 'unload'):
                check = groups['repeat', direction]
                curve = model['lengths'][name][direction]
                original = reference['lengths'][name][direction]
                low, high = original['fit_range_N']
                if check[0, 0] < low or check[-1, 0] > high:
                    raise ValueError(f'{setup} repeat outside reference {direction} range')
                predicted = (original['length_at_reference_mm'] -
                             original['compression_mm_per_N'] * (check[:, 0] - reference['reference_N']))
                residual = check[:, col] - predicted
                bounds = {cycle: endpoints(groups[cycle, direction], col, force, error)
                          for cycle in ('fit', 'repeat')}
                for cycle, result in bounds.items():
                    if result['secant_N_per_mm'] is None:
                        warnings.append(f'{name} {direction} {cycle} endpoint stiffness unresolved')
                outputs[name][direction] = dict(
                    **bounds, own_peak_mm=curve['repeat_peak_abs_mm'],
                    reference_peak_mm=np.max(abs(residual)),
                    measured_minus_reference_mean_mm=np.mean(residual))
        reports.append(dict(record=record, changed=changed, lengths=outputs, warnings=warnings))
    if not reports:
        raise ValueError('Supply at least one completed index row')
    return dict(reference_setup=reference['setup'], reports=reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('index', type=Path, nargs='?')
    action.add_argument('--template', type=Path, help='Write an empty index with column names')
    action.add_argument('--example', action='store_true', help='Read the three virtual_corner.py sheets')
    args = parser.parse_args()
    try:
        if args.template:
            args.template.parent.mkdir(parents=True, exist_ok=True)
            with args.template.open('x', newline='', encoding='utf-8') as stream:
                csv.writer(stream).writerow(HEADER)
            return
        if args.example:
            report = validate(Path(__file__).resolve().parent / 'results' / 'rig', example())
        else:
            with args.index.open(newline='', encoding='utf-8-sig') as stream:
                rows = csv.reader(stream, strict=True)
                if tuple(next(rows, ())) != HEADER:
                    raise ValueError('Expected ' + ','.join(HEADER))
                report = validate(args.index.parent, rows)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OSError, csv.Error, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
