"""Cross-check the inertia and gravity terms for a prescribed corner motion.

Run python -B -m cad.assembly_dynamics CORNER.zip --help. Inputs are a trusted
URDF archive and either a preflight reference in degrees or an explicit trial
guide. JSON gives kg, m, kg m², N m and J in the fixed root frame, Z up.
This checks inertial transfer, excluding contact, drive, preload and friction.
"""
import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import mujoco as mj
import numpy as np

from cad.assembly_import import (check_chain, check_compiler, distinct, inventory,
                                 preflight, require, vector)
from cad.check_cad import load_export

G = 9.81  # diagnostic gravity in m/s²


def turn(axis, angle):
    """Right-handed rotation about a unit vector."""
    x, y, z = axis
    skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + np.sin(angle) * skew + (1 - np.cos(angle)) * (skew @ skew)


def xyz(attrs, key):
    """URDF joint origins default to the identity transform."""
    return vector([float(x) for x in attrs.get(key, '0 0 0').split()], 3, key)


def frames(joints, inertials, q, slope):
    """Resolve link origins and their derivatives per signed hip radian from XML."""
    edges = distinct((j.find('child').attrib['link'], j) for j in joints)
    root, = set(inertials) - set(edges)
    out = {root: (np.zeros(3), np.eye(3), np.zeros(3), np.zeros(3))}
    while edges:
        count = len(edges)
        for child, joint in list(edges.items()):
            parent = joint.find('parent').attrib['link']
            if parent not in out:
                continue
            p, rot, v, omega = out[parent]
            origin = joint.find('origin')
            attrs = {} if origin is None else origin.attrib

            d = rot @ xyz(attrs, 'xyz')
            rpy = xyz(attrs, 'rpy')
            for axis, angle in zip(np.eye(3)[::-1], rpy[::-1]):
                rot = rot @ turn(axis, angle)
            velocity = v + np.cross(omega, d)
            if joint.get('type') != 'fixed':
                name = joint.attrib['name']
                axis = xyz(joint.find('axis').attrib, 'xyz')
                axis /= np.linalg.norm(axis)
                omega = omega + rot @ axis * slope[name]
                rot = rot @ turn(axis, q[name])
            out[child] = p + d, rot, velocity, omega
            del edges[child]
        require(len(edges) < count, 'disconnected joint tree')
    require(set(out) == set(inertials), 'joint tree and link set disagree')
    return out


def sample(model, joints, inertials, hip, wheel, q, slope):
    """Compare the XML rigid-body energy sum to projected MuJoCo terms at rest."""
    data = mj.MjData(model)
    direction = np.zeros(model.nv)
    for name, angle in q.items():
        j = model.joint(name).id
        if model.jnt_limited[j]:
            lo, hi = model.jnt_range[j]
            require(lo <= angle <= hi, f'{name} outside exported limits')
        data.qpos[model.jnt_qposadr[j]] = angle
        direction[model.jnt_dofadr[j]] = slope[name]
    mj.mj_forward(model, data)
    mv = np.empty_like(direction)
    mj.mj_mulM(model, data, mv, direction)
    state = frames(joints, inertials, q, slope)
    first = np.zeros(3)
    inertia = gravity = peak = 0.
    for name, (mass, com, ic) in inertials.items():
        p, r, velocity, omega = state[name]
        center = p + r @ com
        peak = max(peak, np.linalg.norm(center - data.body(name).xipos))
        first += mass * center
        speed = velocity + np.cross(omega, r @ com)
        local = r.T @ omega
        inertia += mass * (speed @ speed) + local @ ic @ local
        gravity += mass * G * speed[2]
    errors = dict(com_m=float(peak), inertia_kg_m2=float(abs(inertia - direction @ mv)),
                  hold_Nm=float(abs(gravity - direction @ data.qfrc_bias)))
    require(errors['com_m'] <= 1e-8 and errors['inertia_kg_m2'] <= 1e-7
            and errors['hold_Nm'] <= 1e-7, f'rigid-body cross-check failed: {errors}')
    axle = state[model.body(model.jnt_bodyid[model.joint(wheel).id]).name][0]
    return dict(hip_deg=float(np.degrees(q[hip])), axle_z_m=float(axle[2]),
                com_m=(first / model.body_mass.sum()).tolist(), potential_J=float(G * first[2]),
                effective_inertia_kg_m2=float(inertia), hold_Nm=float(gravity)), errors


def inspect(path, *, guided=None, reference=None):
    """Use the historical diagnostic or piecewise linear interpolation of all reference joints."""
    require((guided is None) != (reference is None), 'select exactly one trajectory')
    summary, inertials, moving = inventory(path)
    require(not summary['blockers'], ' / '.join(summary['blockers']))
    if reference is not None:
        preflight(path, reference)
        require(reference['sha256'] == summary['sha256'], 'archive changed during inspection')
        hip, knee, wheel = (reference[k] for k in ('hip', 'knee', 'wheel'))
        poses = [p['q_deg'] for p in reference['poses']]
        mode = 'linear interpolation of preflight poses'
    else:
        hip, knee, wheel = guided
        require(len(set(guided)) == 3 and set(guided) <= set(moving), 'invalid guided joint map')
        poses = [{**dict.fromkeys(moving, 0.), hip: a, knee: 2 * a} for a in (30., 25.)]
        mode = 'diagnostic knee = 2 hip, all other relative angles zero'
    model, info = load_export(path)
    tree, _, raw = load_export(path, raw=True)
    require(info['sha256'] == raw['sha256'] == summary['sha256'], 'archive changed during inspection')
    check_compiler(model, inertials)
    model.opt.gravity[:] = [0., 0., -G]
    blockers = []
    try:
        check_chain(model, moving, hip, knee, wheel)
    except ValueError as exc:
        blockers.append(str(exc))
    segments, peaks = [], {}
    for a, b in zip(poses, poses[1:]):
        span = b[hip] - a[hip]
        require(span != 0, 'each segment needs a nonzero hip sweep')
        slope = {j: (b[j] - a[j]) / span for j in moving}
        rows = []
        # Preserve constant joints at their exact limits and both endpoints.
        angles = np.linspace([a[j] for j in moving], [b[j] for j in moving], 11)
        for pose in np.deg2rad(angles):
            q = dict(zip(moving, pose, strict=True))
            row, errors = sample(model, tree.findall('joint'), inertials, hip, wheel, q, slope)
            rows.append(row)
            for name, value in errors.items():
                peaks[name] = max(peaks.get(name, 0.), value)
        segments.append(dict(radians_per_hip_rad=slope, samples=rows,
                             lift_work_J=rows[-1]['potential_J'] - rows[0]['potential_J'],
                             axle_rise_mm=1000 * (rows[-1]['axle_z_m'] - rows[0]['axle_z_m'])))
    hip_body = model.jnt_bodyid[model.joint(hip).id]
    return dict(status='blocked' if blockers else 'inspection only', blockers=blockers,
                sha256=info['sha256'], mode=mode, total_kg=info['source_mass_sum_kg'],
                hip_subtree_kg=float(model.body_subtreemass[hip_body]),
                peak_errors=peaks, segments=segments)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--guided', nargs=3, metavar=('HIP', 'KNEE', 'WHEEL'),
                      help='hip 30 to 25 degrees, knee = 2 hip, all other joints at zero')
    mode.add_argument('--reference', type=Path, help='assembly_import JSON with signed unwrapped angles')
    args = parser.parse_args()
    try:
        ref = None
        if args.reference:
            ref = json.loads(args.reference.read_text(encoding='utf-8'), object_pairs_hook=distinct)
        report = inspect(args.archive, guided=args.guided, reference=ref)
        print(json.dumps(report, indent=2, allow_nan=False))
        return int(report['status'] == 'blocked')
    except (ValueError, KeyError, TypeError, AttributeError, OSError, BadZipFile, ParseError,
            OverflowError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
