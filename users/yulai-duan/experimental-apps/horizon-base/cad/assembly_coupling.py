"""Exercise a two-input corner in MuJoCo with explicit signed gear relations.

Run python -B -m cad.assembly_coupling CORNER.zip SETTINGS.json. Use a trusted
single-leg URDF archive. Angles in degrees, ratios in rad/rad, outputs in SI
unless labeled. No tire, contact, drive limits, spring, backlash or asset edits.
The signed ratios are hypotheses until independently checked against CAD poses.
"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import BadZipFile

import mujoco as mj
import numpy as np

from cad.assembly_dynamics import G, sample
from cad.assembly_import import (check_chain, check_compiler, distinct, inventory,
                                 number, preflight, require, vector)
from cad.check_cad import load_export


def _matrix(model):
    """Read the compiled equality Jacobian in model coordinate order."""
    require(model.nq == model.nv == model.njnt == model.neq + 2 and
            np.all(np.isin(model.eq_type, [mj.mjtEq.mjEQ_JOINT, mj.mjtEq.mjEQ_TENDON])) and
            np.all(model.eq_active0) and
            not np.any(model.qpos0) and not np.any(model.eq_data[:, [0, 2, 3, 4]]),
            'expected two inputs and zero-offset linear joint equalities')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    require(data.ne == model.neq and not mj.mj_isSparse(model), 'expected dense active constraints')
    return data.efc_J.reshape(-1, model.nv)[:model.neq].copy()


def basis(model, hip, drive):
    """Map [hip, drive] to all joint positions or rates in MuJoCo order."""
    a = _matrix(model)
    free = [model.joint(name).id for name in (hip, drive)]
    system = np.vstack((a, np.eye(model.nv)[free]))
    require(np.linalg.matrix_rank(system) == model.nv, 'rank loss or dependent inputs')
    p = np.linalg.solve(system, np.eye(model.nv)[:, -2:])
    require(np.all(np.linalg.norm(p, axis=1) > 1e-12), 'a gear cycle immobilizes a joint')
    return p


def _axes(model):
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return {model.joint(i).name: data.xaxis[i].tolist() for i in range(model.njnt)}


def coupled_model(path, *, hip, knee, wheel, drive, relations, expected_axes=None):
    """Compile pairs (dependent, driver, signed ratio) or linear sums {joint: coefficient} = 0."""
    summary, inertials, moving = inventory(path)
    require(not summary['blockers'], ' / '.join(summary['blockers']))
    require(len({hip, knee, wheel, drive}) == 4 and {hip, knee, wheel, drive} <= set(moving),
            'need four distinct mapped joints')
    root, _, raw = load_export(path, raw=True)
    require(raw['sha256'] == summary['sha256'], 'archive changed during inspection')
    options = ET.SubElement(root, 'mujoco')
    ET.SubElement(options, 'compiler', fusestatic='false', inertiafromgeom='false')
    spec = mj.MjSpec.from_string(ET.tostring(root, encoding='unicode'))
    require(len(relations) == len(moving)-2, 'need one relation per dependent degree of freedom')
    solver = dict(active=True, solref=[.001, 1.], solimp=[.9999, .9999, .001, .5, 2.])
    for i, relation in enumerate(relations):
        if isinstance(relation, dict):
            require(len(relation) >= 2 and set(relation) <= set(moving), 'invalid carrier relation')
            name = f'carrier_{i}'
            fixed = spec.add_tendon(name=name)
            for joint, weight in relation.items():
                require(number(weight, 'coefficient') != 0, 'zero coefficient')
                fixed.wrap_joint(joint, weight)
            spec.add_equality(type=mj.mjtEq.mjEQ_TENDON, objtype=mj.mjtObj.mjOBJ_TENDON,
                              name1=name, data=[0., 1.]+[0.]*9, **solver)
        else:
            dep, driver, ratio = relation
            require(dep in moving and driver in moving and dep != driver and number(ratio, 'ratio') != 0,
                    'invalid signed gear relation')
            spec.add_equality(type=mj.mjtEq.mjEQ_JOINT, objtype=mj.mjtObj.mjOBJ_JOINT,
                              name1=dep, name2=driver, data=[0., ratio]+[0.]*9, **solver)
    model = spec.compile()
    model.opt.jacobian = mj.mjtJacobian.mjJAC_DENSE
    model.opt.gravity[:] = [0., 0., -G]
    model.opt.timestep = .00025
    check_compiler(model, inertials)
    ids = check_chain(model, moving, hip, knee, wheel)
    p = basis(model, hip, drive)
    require(abs(p[ids[knee], 0]) > 1e-12 and abs(p[ids[wheel], 1]) > 1e-12,
            'knee must respond to hip and wheel to drive')
    axes = _axes(model)
    if expected_axes is not None:
        require(set(expected_axes) == set(axes), 'incomplete axis map')
    for name, axis in axes.items():
        require(np.linalg.norm(np.cross(axes[hip], axis)) < 1e-4, f'{name}: nonparallel hinge')
        if expected_axes is not None:
            expected = vector(expected_axes[name], 3, name)
            require(np.linalg.norm(expected-axis) < 1e-4, f'{name}: signed axis mismatch')
    # Check the requested signs separately from MuJoCo's compiled coefficients.
    for relation in relations:
        if isinstance(relation, dict):
            residual = sum(weight*p[ids[name]] for name, weight in relation.items())
        else:
            dep, driver, ratio = relation
            residual = p[ids[dep]] - ratio*p[ids[driver]]
        require(np.max(abs(residual)) < 1e-9, 'compiled relation mismatch')
    return model


def _project(model, data, p):
    columns = np.empty((2, model.nv))
    for target, source in zip(columns, p.T):
        mj.mj_mulM(model, data, target, source.copy())
    return p.T @ columns.T


def _rollout(model, p, free, channel, step):
    """Apply inverse-dynamics effort only at the two inputs. Never project the state."""
    a, data = _matrix(model), mj.MjData(model)
    start = p @ np.deg2rad([27.5, 0.])
    data.qpos[:] = start
    model.opt.timestep = step
    peak = 0.
    for _ in range(round(.020 / step)):
        mj.mj_forward(model, data)
        require(data.ne == model.neq, 'inactive equality')
        target = _project(model, data, p)[:, channel]*10.
        data.qfrc_applied[free] = target + p.T @ (data.qfrc_bias-data.qfrc_passive)
        mj.mj_step(model, data)
        peak = max(peak, float(np.max(abs(a @ data.qpos))))
    velocity_error = float(np.max(abs(data.qvel - .2*p[:, channel])))
    require(not np.any(data.warning.number) and peak < 1e-5 and velocity_error < 1e-3,
            'constraint or signed velocity tracking failed')
    return dict(input=model.joint(free[channel]).name, step_s=step, max_gear_error_rad=peak,
                max_rate_error_rad_s=velocity_error, final_rates_rad_s=data.qvel.tolist(),
                change_rad=(data.qpos-start).tolist())


def diagnose(path, *, hip, knee, wheel, drive, relations, expected_axes=None,
             reference=None, angle_tolerance_deg=None, measured_changes_deg=None):
    """Run two static sweeps and four short independent dynamics tests."""
    summary, inertials, _ = inventory(path)
    model = coupled_model(path, hip=hip, knee=knee, wheel=wheel, drive=drive,
                          relations=relations, expected_axes=expected_axes)
    tree, _, raw = load_export(path, raw=True)
    require(raw['sha256'] == summary['sha256'], 'archive changed during inspection')
    p = basis(model, hip, drive)
    names = [model.joint(i).name for i in range(model.nv)]
    free = [names.index(hip), names.index(drive)]
    validation = 'no complete independent angle dataset supplied'
    require(reference is None or measured_changes_deg is None, 'choose one source of angle evidence')
    if reference is not None or measured_changes_deg is not None:
        tolerance = number(angle_tolerance_deg, 'angle tolerance', positive=True)
    if reference is not None:
        require([reference[k] for k in ('hip', 'knee', 'wheel')] == [hip, knee, wheel]
                and reference['sha256'] == raw['sha256'], 'reference mapping or archive mismatch')
        preflight(path, reference)
        q = np.array([[pose['q_deg'][k] for k in names] for pose in reference['poses']])
        changes = q[1:]-q[0]
        validation = 'consistent with supplied poses'
    if measured_changes_deg is not None:
        require(len(measured_changes_deg) >= 2 and all(set(row) == set(names) for row in measured_changes_deg),
                'need two or more changes covering every joint')
        changes = q = np.array([[number(row[k], k) for k in names] for row in measured_changes_deg])
        validation = 'signed changes consistent only. Absolute zero unverified.'
    if reference is not None or measured_changes_deg is not None:
        excitation = np.linalg.svd(changes[:, free], compute_uv=False)
        require(excitation.size == 2 and excitation[-1] > 2*tolerance,
                'need independent signed hip and drive sweeps')
        require(np.min(np.max(abs(changes), axis=0)) > 2*tolerance, 'unresolved shaft signs')
        require(np.max(abs(q-q[:, free]@p.T)) <= tolerance, 'signed ratio disagrees with CAD poses')
    axes = _axes(model)
    data = mj.MjData(model)

    def pose(h, spin, channel):
        data.qpos[:] = p @ np.deg2rad([h, spin])
        mj.mj_forward(model, data)
        q, slope = dict(zip(names, data.qpos)), dict(zip(names, p[:, channel]))
        row, _ = sample(model, tree.findall('joint'), inertials, hip, wheel, q, slope)
        inertia = _project(model, data, p)
        jac = np.empty((3, model.nv))
        j = names.index(wheel)
        mj.mj_jacBody(model, data, None, jac, model.jnt_bodyid[j])
        require(np.linalg.eigvalsh(inertia)[0] > 0, 'invalid projected inertia')
        return dict(q_deg=np.rad2deg(data.qpos).tolist(),
                    axle_mm=(1000*data.xanchor[j]).tolist(),
                    wheel_spin_per_input=(data.xaxis[j] @ jac @ p).tolist(),
                    inertia_kg_m2=inertia.tolist(), hold_Nm=(p.T@data.qfrc_bias).tolist(),
                    potential_J=row['potential_J'])

    lift = [pose(h, 0., 0) for h in np.linspace(30., 25., 11)]
    spin = [pose(27.5, s, 1) for s in (-5., 0., 5.)]
    delta = np.subtract(lift[-1]['axle_mm'], lift[0]['axle_mm'])
    drift = np.max(np.linalg.norm(np.subtract([r['axle_mm'] for r in spin], spin[1]['axle_mm']), axis=1))
    require(np.linalg.norm(delta) > 1e-6 and drift < 1e-6, 'unresolved lift or drive moves axle')
    trials = [_rollout(model, p, free, i, dt) for dt in (.00025, .000125) for i in (0, 1)]
    return dict(status='inspection only', relation_evidence=validation, sha256=raw['sha256'],
                joints=names, input_order=[hip, drive], axes_at_zero=axes,
                axis_evidence='export only' if expected_axes is None else 'matches supplied axes',
                basis=p.tolist(), relations=relations, rank=int(np.linalg.matrix_rank(_matrix(model))),
                axle_delta_mm=delta.tolist(), spin_axle_drift_mm=float(drift),
                lift_work_J=lift[-1]['potential_J']-lift[0]['potential_J'],
                lift=lift, spin=spin, forward_trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('settings', type=Path)
    args = parser.parse_args()
    try:
        settings = json.loads(args.settings.read_text(encoding='utf-8'), object_pairs_hook=distinct)
        result = diagnose(args.archive, **settings)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, BadZipFile, ET.ParseError,
            OverflowError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
