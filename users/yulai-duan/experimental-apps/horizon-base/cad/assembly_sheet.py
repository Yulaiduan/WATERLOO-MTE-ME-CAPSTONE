"""Create or check independent CAD measurements for one trusted URDF ZIP.

Run python -B -m cad.assembly_sheet --help. CSV headings specify kg, m, kg m²,
mm and degrees. JSON reports summarize inspection. A reference can be saved
only after import and dynamics checks. No model writes or proof of provenance.
"""
import argparse
import csv
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import numpy as np

from cad.assembly_dynamics import inspect
from cad.assembly_import import check_chain, check_compiler, inventory, number, require
from cad.check_cad import load_export


HEADER = ('section', 'item', 'field', 'unit', 'value', 'occurrence_id')
TOLERANCES = dict(mass_kg='kg', com_m='m', inertia_kg_m2='kg*m^2', point_mm='mm', axis='1')
TENSOR = ('xx', 'yy', 'zz', 'xy', 'xz', 'yz')
POINTS = ('hip_mm', 'knee_mm', 'axle_mm', 'wheel_axis')


def label(value):
    require(value and value == value.strip() and value[0] not in '=+-@'
            and value.isprintable(), 'expected a plain text label')
    return value


def worksheet(path, revision, configuration, chain, poses=2):
    """Check the mapped chain before asking anyone to collect measurements."""
    require(poses >= 2, 'need at least two poses')
    summary, inertials, moving = inventory(path)
    require(not summary['blockers'], ' / '.join(summary['blockers']))
    model, info = load_export(path)
    require(info['sha256'] == summary['sha256'], 'archive changed during inspection')
    check_compiler(model, inertials)
    check_chain(model, moving, *chain)
    fixed = dict(sha256=summary['sha256'], revision=label(revision),
                 configuration=label(configuration), hip=chain[0], knee=chain[1], wheel=chain[2])
    rows = [('archive', 'fixed', name, 'text', label(value), '') for name, value in fixed.items()]

    def blank(section, item, field, unit):
        rows.append((section, label(item), label(field), unit, '', ''))

    for source in ('mass', 'poses'):
        for field in ('revision', 'configuration', 'source'):
            blank('report', source, field, 'text')
    blank('report', 'poses', 'root_frame', 'text')
    blank('report', 'mass', 'total', 'kg')
    for key, unit in TOLERANCES.items():
        blank('tolerance', 'absolute', key, unit)
    for name in inertials:
        blank('bom', name, 'mass', 'kg')
        for axis in 'xyz':
            blank('link', name, 'com_'+axis, 'm')
        for axis in TENSOR:
            blank('link', name, 'inertia_'+axis, 'kg*m^2')
    for index in range(1, poses+1):
        pose = f'P{index}'
        for joint in moving:
            blank('angle', pose, joint, 'deg')
        for key in POINTS:
            for axis in 'xyz':
                blank('pose', pose, key+'_'+axis, '1' if key == 'wheel_axis' else 'mm')
    return rows


def read_reference(expected, stream):
    """Check CSV labels, coverage and revision before constructing the JSON reference."""
    rows = csv.reader(stream, strict=True)
    require(tuple(next(rows, ())) == HEADER, 'incorrect header')
    expected_keys = {r[:4]: r[4] for r in expected}
    seen, values, bom, ids, missing = set(), {}, {}, set(), []
    for line, row in enumerate(rows, 2):
        require(len(row) == len(HEADER), f'bad column count on row {line}')
        section, item, key, unit, value, uid = row
        index = (section, item, key, unit)
        require(index in expected_keys, f'unknown row or wrong unit on row {line}')
        require(index not in seen or section == 'bom', f'duplicate field on row {line}')
        seen.add(index)
        if section == 'archive':
            require(value == expected_keys[index], f'archive {key} mismatch')
        if section == 'bom':
            if not uid:
                missing.append(f'{item} occurrence ID on row {line}')
            else:
                require(label(uid) not in ids, f'duplicate occurrence on row {line}')
                ids.add(uid)
        else:
            require(not uid, f'occurrence ID outside BOM on row {line}')
        if not value:
            missing.append(f'{item} {key} on row {line}')
        elif section == 'bom':
            bom.setdefault(item, {})[uid] = number(float(value), key, positive=True)
        else:
            values[section, item, key] = (label(value) if unit == 'text'
                                          else number(float(value), key))
    require(seen == set(expected_keys), 'incomplete row set')
    require(not missing, f'{len(missing)} blank cells. First missing fields: ' + ', '.join(missing[:4]))
    ref = {r[2]: r[4] for r in expected if r[0] == 'archive'}
    for source in ('mass', 'poses'):
        for key in ('revision', 'configuration'):
            require(values['report', source, key] == ref[key], f'{source} {key} mismatch')
    ref['reference_source'] = json.dumps({s: values['report', s, 'source'] for s in ('mass', 'poses')})
    ref['root_frame'] = values['report', 'poses', 'root_frame']
    ref['total_kg'] = values['report', 'mass', 'total']
    ref['tolerance'] = {k: values['tolerance', 'absolute', k] for k in TOLERANCES}
    ref['links'] = {
        name: dict(instances_kg=occurrences,
                   com_m=[values['link', name, 'com_'+a] for a in 'xyz'],
                   inertia_kg_m2=[values['link', name, 'inertia_'+a] for a in TENSOR])
        for name, occurrences in bom.items()}
    poses = {}
    for section, pose, joint, *_ in expected:
        if section == 'angle':
            poses.setdefault(pose, {})[joint] = values[section, pose, joint]
    ref['poses'] = [dict(q_deg=angles, **{
        key: [values['pose', pose, key+'_'+a] for a in 'xyz'] for key in POINTS})
        for pose, angles in poses.items()]
    return ref


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--configuration', required=True)
    parser.add_argument('--chain', nargs=3, metavar=('HIP', 'KNEE', 'WHEEL'), required=True)
    parser.add_argument('--poses', type=int, default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new', type=Path, help='write an empty CSV at a fresh path')
    mode.add_argument('--check', type=Path, help='read a completed CSV')
    parser.add_argument('--save-reference', type=Path, help='save checked JSON at a fresh path')
    args = parser.parse_args()
    try:
        rows = worksheet(args.archive, args.revision, args.configuration, args.chain, args.poses)
        if args.new:
            require(not args.save_reference, 'only completed CSVs support reference export')
            with args.new.open('x', encoding='utf-8', newline='') as out:
                csv.writer(out).writerows([HEADER, *rows])
            print(json.dumps(dict(status='unverified worksheet', rows=len(rows),
                                  blanks=sum((not r[4]) + (r[0] == 'bom') for r in rows))))
        else:
            with args.check.open(encoding='utf-8-sig', newline='') as stream:
                reference = read_reference(rows, stream)
            report = inspect(args.archive, reference=reference)  # Includes the independent preflight.
            require(not report['blockers'], ' / '.join(report['blockers']))
            if args.save_reference:
                with args.save_reference.open('x', encoding='utf-8') as out:
                    json.dump(reference, out, indent=2, allow_nan=False)
            print(json.dumps(dict(status=report['status'], segments=len(report['segments']),
                                  peak_errors=report['peak_errors']), allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, BadZipFile, ParseError,
            OverflowError, np.linalg.LinAlgError, csv.Error) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
