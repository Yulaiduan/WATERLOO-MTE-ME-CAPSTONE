"""Preflight a trusted single-corner URDF ZIP against independent CAD data.

Run python -B -m cad.assembly_import CORNER.zip --help for supported modes.
JSON stdout uses kg, m, kg m², degrees and mm as labeled. No contacts, dynamics,
actuation, asset writes or generated defaults for missing physical inputs.
"""
import argparse
import json
import math
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import mujoco as mj
import numpy as np

from cad.check_cad import load_export


def require(condition, message):
    if not condition:
        raise ValueError(message)


def distinct(items):
    """Reject duplicate keys instead of silently overwriting a BOM row."""
    result = {}
    for key, value in items:
        require(key not in result, f'duplicate key {key}')
        result[key] = value
    return result


def number(value, label, positive=False):
    require(type(value) in (float, int) and math.isfinite(value)
            and (not positive or value > 0), f'invalid {label}')
    return value


def vector(values, size, label):
    require(isinstance(values, list) and len(values) == size, f'invalid {label}')
    return np.array([number(x, label) for x in values], dtype=float)


def tensor(values):
    """[xx, yy, zz, xy, xz, yz] about the COM, actual matrix entries."""
    xx, yy, zz, xy, xz, yz = values
    mat = np.array([[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]])
    moments = np.linalg.eigvalsh(mat)
    require(moments[0] > 0 and moments[2] <= (moments[0] + moments[1]) * (1 + 1e-12),
            'invalid principal moments')
    return mat


def rotation(quat):
    mat = np.empty(9)
    mj.mju_quat2Mat(mat, quat)
    return mat.reshape(3, 3)


def read_inertial(link):
    """Express the URDF inertial tensor in the link axes, still about its COM."""
    require(len(link.findall('inertial')) == 1, 'need exactly one inertial')
    node = link.find('inertial')
    for key in ('mass', 'origin', 'inertia'):
        require(len(node.findall(key)) == 1, f'need one explicit inertial {key}')
    mass = number(float(node.find('mass').attrib['value']), 'mass', positive=True)
    origin = node.find('origin')
    com, rpy = (vector([float(x) for x in origin.attrib[k].split()], 3, k)
                for k in ('xyz', 'rpy'))
    quat = np.empty(4)
    mj.mju_euler2Quat(quat, rpy, 'XYZ')  # extrinsic roll, pitch, yaw
    rot = rotation(quat)
    props = node.find('inertia').attrib
    entries = [number(float(props[k]), k) for k in ('ixx', 'iyy', 'izz', 'ixy', 'ixz', 'iyz')]
    inertia = rot @ tensor(entries) @ rot.T
    return mass, com, inertia


def inventory(path):
    root, _, info = load_export(path, raw=True)
    links = distinct((link.attrib['name'], link) for link in root.findall('link'))
    joints = distinct((j.attrib['name'], j) for j in root.findall('joint'))
    require(links and all(links) and all(joints), 'missing link or joint names')
    errors, inertials = [], {}
    for name, element in links.items():
        try:
            inertials[name] = read_inertial(element)
        except (KeyError, ValueError, np.linalg.LinAlgError) as exc:
            errors.append(f'{name}: {exc}')
    moving = {name: j for name, j in joints.items() if j.get('type') != 'fixed'}
    if any(j.get('type') not in ('continuous', 'revolute') for j in moving.values()):
        errors.append('only a corner with hinge joints is supported')
    else:
        for name, joint in moving.items():
            try:
                axis = joint.find('axis')
                require(axis is not None, 'missing signed axis')
                direction = vector([float(v) for v in axis.attrib['xyz'].split()], 3, 'axis')
                require(abs(np.linalg.norm(direction) - 1) < 1e-5, 'invalid joint axis')
                if joint.get('type') == 'revolute':
                    bounds = joint.find('limit')
                    require(bounds is not None, 'missing revolute limits')
                    lo, hi = (number(float(bounds.attrib[k]), k) for k in ('lower', 'upper'))
                    require(lo < hi, 'invalid revolute limits')
            except (KeyError, ValueError) as exc:
                errors.append(f'{name}: {exc}')
    if info['mimic_count']:
        errors.append('mimic relations need explicit review before use')
    summary = dict(sha256=info['sha256'], source_mass_sum_kg=info['source_mass_sum_kg'],
                   link_mass_kg={n: value[0] for n, value in inertials.items()},
                   parts=info['parts'], joint_links=info['parents'], blockers=errors)
    return summary, inertials, moving


def template(summary, moving):
    """Populate identity fields only. Leave the comparison measurements blank."""
    def pose():
        return dict(q_deg=dict.fromkeys(moving), hip_mm=None, knee_mm=None,
                    axle_mm=None, wheel_axis=None)

    return dict(sha256=summary['sha256'], revision=None, configuration=None,
                reference_source=None, root_frame=None, hip=None, knee=None, wheel=None,
                tolerance=dict.fromkeys(('mass_kg', 'com_m', 'inertia_kg_m2', 'point_mm', 'axis')),
                total_kg=None, links={name: dict(instances_kg={}, com_m=None, inertia_kg_m2=None)
                                     for name in summary['link_mass_kg']},
                poses=[pose(), pose()])


def check_compiler(model, inertials):
    require(model.nbody == len(inertials) + 1, 'compiled body count mismatch')
    peak = 0.0
    for name, (kg, com, inertia) in inertials.items():
        body = model.body(name)
        rot = rotation(body.iquat)
        compiled = rot @ np.diag(body.inertia) @ rot.T
        # Compiler roundoff checks are independent of the CAD tolerance.
        for actual, raw in ((body.mass[0], kg), (body.ipos, com), (compiled, inertia)):
            require(np.allclose(actual, raw, atol=1e-10, rtol=1e-7),
                    f'{name}: compiler changed mass, COM or tensor')
        peak = max(peak, float(np.max(np.abs(compiled - inertia))))
    return peak


def check_mass(model, inertials, ref, tol):
    links = ref['links']
    require(isinstance(links, dict) and set(links) == set(inertials), 'CAD link set mismatch')
    total, seen = 0.0, set()
    for name, (kg, com, inertia) in inertials.items():
        row = links[name]
        instances = row['instances_kg']
        require(isinstance(instances, dict) and instances, f'{name}: missing BOM')
        expected = 0.0
        for uid, mass in instances.items():
            require(isinstance(uid, str) and uid.strip() and uid == uid.strip() and uid not in seen,
                    f'duplicate or empty occurrence {uid}')
            seen.add(uid)
            expected += number(mass, uid, positive=True)
        total += expected
        require(abs(kg - expected) <= tol['mass_kg'], f'{name}: mass mismatch')
        require(np.linalg.norm(com - vector(row['com_m'], 3, 'COM')) <= tol['com_m'],
                f'{name}: center of mass mismatch')
        target = tensor(vector(row['inertia_kg_m2'], 6, 'tensor'))
        require(np.max(np.abs(inertia - target)) <= tol['inertia_kg_m2'],
                f'{name}: inertia mismatch')
    gross = number(ref['total_kg'], 'total_kg', positive=True)
    require(max(abs(value - gross) for value in (total, model.body_mass.sum())) <= tol['mass_kg'],
            'gross mass differs from independent assembly total')
    return len(seen)


def check_chain(model, moving, hip, knee, wheel):
    require(len({hip, knee, wheel}) == 3 and all(j in moving for j in (hip, knee, wheel)),
            'need three distinct mapped revolute axes')
    require(model.nq == model.njnt == len(moving), 'compiled joint set mismatch')
    ids = {name: model.joint(name).id for name in moving}
    for parent, child in ((hip, knee), (knee, wheel)):
        body = model.body_parentid[model.jnt_bodyid[ids[child]]]
        while body and body != model.jnt_bodyid[ids[parent]]:
            body = model.body_parentid[body]
        require(body, f'{child} must descend from {parent}')
    return ids


def check_motion(model, moving, ref, tol):
    hip, knee, wheel = (ref[key] for key in ('hip', 'knee', 'wheel'))
    ids = check_chain(model, moving, hip, knee, wheel)
    poses = ref['poses']
    require(isinstance(poses, list) and len(poses) >= 2, 'need at least two CAD poses')
    require(tol['axis'] < 1, 'axis tolerance cannot distinguish sign')
    data = mj.MjData(model)
    points, expected, residuals = [], [], []
    for i, pose in enumerate(poses):
        q = pose['q_deg']
        require(isinstance(q, dict) and set(q) == set(moving), 'missing or extra joint position')
        for name, index in ids.items():
            angle = math.radians(number(q[name], name))
            if model.jnt_limited[index]:
                lo, hi = model.jnt_range[index]
                require(lo <= angle <= hi, f'pose {i}: {name} outside exported limits')
            data.qpos[model.jnt_qposadr[index]] = angle
        mj.mj_forward(model, data)
        actual = data.xanchor[[ids[hip], ids[knee], ids[wheel]]] * 1000.
        target = np.array([vector(pose[k], 3, k) for k in ('hip_mm', 'knee_mm', 'axle_mm')])
        error = np.linalg.norm(actual - target, axis=1)
        require(np.all(error <= tol['point_mm']), f'pose {i}: CAD joint position mismatch')
        axis = vector(pose['wheel_axis'], 3, 'wheel axis')
        require(abs(np.linalg.norm(axis) - 1) < 1e-6 and
                np.linalg.norm(data.xaxis[ids[wheel]] - axis) <= tol['axis'],
                f'pose {i}: signed wheel axis mismatch')
        points.append(actual)
        expected.append(target)
        residuals.append(float(error.max()))
    for name in (hip, knee):
        require(np.ptp([p['q_deg'][name] for p in poses]) > 0, f'no {name} sweep')
    for values in (points, expected):
        relative = np.array(values)[:, 1:] - np.array(values)[:, :1]
        span = np.linalg.norm(relative - relative[0], axis=2).max(axis=0)
        require(np.all(span > 2 * tol['point_mm']), 'knee or axle motion unresolved relative to hip')
    return dict(poses=len(poses), max_point_error_mm=max(residuals),
                axle_from_hip_mm=[(v[2] - v[0]).tolist() for v in points])


def preflight(path, reference):
    summary, inertials, moving = inventory(path)
    require(not summary['blockers'], ' / '.join(summary['blockers']))
    require(reference['sha256'] == summary['sha256'], 'archive digest mismatch')
    for field in ('revision', 'configuration', 'reference_source', 'root_frame'):
        value = reference[field]
        require(isinstance(value, str) and value.strip(), f'missing {field}')
    tol = {k: number(reference['tolerance'][k], k, positive=True)
           for k in template(summary, moving)['tolerance']}
    model, info = load_export(path)
    require(info['sha256'] == summary['sha256'], 'archive changed during inspection')
    error = check_compiler(model, inertials)
    count = check_mass(model, inertials, reference, tol)
    result = check_motion(model, moving, reference, tol)
    return dict(status='consistent', sha256=summary['sha256'], revision=reference['revision'],
                configuration=reference['configuration'], root_frame=reference['root_frame'],
                source_mass_sum_kg=summary['source_mass_sum_kg'], occurrences=count,
                compiled_tensor_error_kg_m2=error, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument('--inventory', action='store_true', help='list link names, masses and parents')
    option.add_argument('--chain', nargs=3, metavar=('HIP', 'KNEE', 'WHEEL'),
                        help='inspect joint ancestry and inertial transfer without a CAD reference')
    option.add_argument('--reference', type=Path)
    option.add_argument('--template', action='store_true')
    args = parser.parse_args()
    try:
        if args.reference:
            ref = json.loads(args.reference.read_text(encoding='utf-8'), object_pairs_hook=distinct)
            report = preflight(args.archive, ref)
        else:
            summary, inertials, moving = inventory(args.archive)
            if args.template:
                require(not summary['blockers'], ' / '.join(summary['blockers']))
                report = template(summary, moving)
            else:
                report = dict(status='inspection only', **summary)
                if args.chain and not summary['blockers']:
                    model, info = load_export(args.archive)
                    require(info['sha256'] == summary['sha256'], 'archive changed during inspection')
                    report['compiled_tensor_error_kg_m2'] = check_compiler(model, inertials)
                    try:
                        check_chain(model, moving, *args.chain)
                    except ValueError as exc:
                        report['blockers'].append(str(exc))
                if report['blockers']:
                    report['status'] = 'blocked'
        print(json.dumps(report, allow_nan=False, indent=2))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, BadZipFile, ParseError,
            OverflowError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1
    return int(report.get('status') == 'blocked')


if __name__ == '__main__':
    raise SystemExit(main())
