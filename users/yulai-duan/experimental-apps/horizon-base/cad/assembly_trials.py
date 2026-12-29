"""Replay standing, height and unloading in a provisional four-corner MuJoCo model.

Run python -B -m cad.assembly_trials CORNER.zip on a trusted V126-format leg.
The JSON reports SI quantities with explicit mm, ms and degree exceptions.
Uses V4 chassis, mounting, tires, servo and contact assumptions. No hardware
access, loaded calibration or replacement of the reference fixture.
"""
import argparse
import json
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

from bridge import compile_host
from cad.assembly_coupling import basis, coupled_model
from cad.assembly_import import inventory, require
from combined_control import Trial, run
from force_replay import PROFILES, lift_force, predict, sample_ms, score
from sim.plant import LINK, NAMES, NEUTRAL, REF, RIDE, fixture_tree
from standing_trials import Profile, StandingPlant

D, H, E, K, W = JOINTS = tuple(f'revolute_{i}' for i in range(1, 6))
AXES = {j: [1 if j == K else -1, 0, 0] for j in JOINTS}
RATIOS = {
    'cad': [(E, D, -2.), (K, H, 2.), (E, W, -1.5)],
    'belt': [{E: 1., D: -.5, H: .5}, (K, H, 2.), {W: 1., E: -2/3, K: -2/3}],
}
HIP_GROUP = 3.56  # kg per V4 joint, already present in its chassis inertia


class BoundedCorner(NamedTuple):
    """Opt-in CAD range for the simulation plant only, in fixture coordinates."""
    parts: dict
    coefficients: np.ndarray
    sha256: str
    hip_range_deg: tuple


def vector(x):
    return ' '.join(map(str, x))


def set_mass(body, mass, center, inertia):
    require(mass > 0, 'nonpositive mass')
    old = body.find('inertial')
    if old is not None:
        body.remove(old)
    entries = [*np.diag(inertia), inertia[0, 1], inertia[0, 2], inertia[1, 2]]
    ET.SubElement(body, 'inertial', pos=vector(center), mass=str(mass), fullinertia=vector(entries))


def corner_data(path, mode):
    """Transfer six link COMs and centroidal tensors into the folded CAD frame."""
    require(mode in RATIOS, 'unknown coupling')
    info, _, _ = inventory(path)
    m = coupled_model(path, hip=H, knee=K, wheel=W, drive=D,
                      relations=RATIOS[mode], expected_axes=AXES)
    require(info['sha256'] == inventory(path)[0]['sha256'], 'changed archive')
    p = basis(m, H, D)
    # The V4 fixture retains H_v4 = pi-q2, K_v4 = q4-pi, S_v4 = -q5.
    # Eliminate the input and knee shaft angles in favour of q2 and q5.
    i = {j: m.joint(j).id for j in JOINTS}
    coeff = p[[i[D], i[E]]] @ np.linalg.inv(p[[i[H], i[W]]])
    require(np.allclose(p[i[K]], [2, 0]), 'incompatible knee multiplier')
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    links = {j: m.jnt_bodyid[i[j]] for j in JOINTS}
    root = m.body_parentid[links[H]]
    parents = [root, root, links[H], links[H], links[K]]
    require(root != 0 and m.nbody == 7 and
            all(m.body_parentid[links[j]] == b for j, b in zip(JOINTS, parents)),
            'requires the six-link V126 tree')
    if info['parts']:
        require(all(info['parts'].get(n) == m.body(links[j]).name for n, j in
                    [('Tibia_Backplate', K), ('Femur_Backplate', H), ('Wheel_Shaft', W)]),
                'visual links disagree with the V126 moving groups')
    for j, y in zip(JOINTS, (0, 0, LINK, LINK, 0)):
        require(np.linalg.norm(d.xanchor[i[j], 1:] - [y, 0.]) < 5e-6, 'unexpected pivot geometry')
    parts = {}
    for key, body in dict(links, fixed=root).items():
        r = d.ximat[body].reshape(3, 3)
        parts[key] = (float(m.body_mass[body]), d.xipos[body].copy(),
                      (r*m.body_inertia[body]) @ r.T)
    return parts, coeff, info['sha256']


def mount(tree, data, keep_hip):
    """Place folded link inertials at the V4 hip datum, mirroring X on the left."""
    if isinstance(data, BoundedCorner):
        require(tree.find('compiler').get('angle') == 'radian', 'expected radians')
        bounds = np.deg2rad(data.hip_range_deg)
        require(bounds.shape == (2,) and 0 <= bounds[0] < bounds[1] <= np.pi,
                'invalid fixture range')
        for name in NAMES:
            j = tree.find(f"worldbody//joint[@name='{name}_hip']")
            require(np.allclose(np.fromstring(j.attrib['range'], sep=' '),
                                np.deg2rad([120., 180.])), 'unexpected V4 hip range')
            j.set('range', vector(bounds))
            j.set('limited', 'true')
    parts, coeff, _ = data[:3]
    body = tree.find('worldbody/body')
    size = 2*np.fromstring(body.find("geom[@name='frame']").get('size'), sep=' ')
    base = float(body.find('inertial').get('mass')) - 4*HIP_GROUP
    set_mass(body, base, np.zeros(3), np.diag(base*((size @ size)-size**2)/12))
    reserve = HIP_GROUP - parts['fixed'][0] - parts[D][0] if keep_hip else 0.
    require(reserve >= 0, 'fixed plus input exceeds hip budget')
    tendon = ET.SubElement(tree.getroot(), 'tendon')
    eq = tree.find('equality')
    for n in NAMES:
        upper = body.find(f"body[@name='{n}_upper']")
        lower, wheel = upper.find('body'), upper.find('body/body')
        hip = np.fromstring(upper.get('pos'), sep=' ')
        knee = np.fromstring(lower.get('pos'), sep=' ')
        axle = np.fromstring(wheel.get('pos'), sep=' ')
        # Transform from the CAD reference frame to each parent at q2=q4=0.
        mirror = np.diag([-1 if n[1] == 'L' else 1, 1, 1])
        flip = np.diag([1, -1, -1])
        lower_pos = flip @ knee
        wheel_pos = lower_pos + axle
        def transfer(node, j, origin, rot):
            m, c, t = parts[j]
            r = rot @ mirror
            set_mass(node, m, rot @ (mirror @ c - origin), r @ t @ r.T)
        transfer(upper, H, np.zeros(3), flip)
        transfer(lower, K, lower_pos, np.eye(3))
        fixed = ET.SubElement(body, 'body', pos=vector(hip), name=n+'_fixed')
        transfer(fixed, 'fixed', np.zeros(3), np.eye(3))
        if reserve:
            spare = ET.SubElement(body, 'body', pos=vector(hip), name=n+'_reserve')
            # Residual from the original hip group at the pivot as a thin disc.
            set_mass(spare, reserve, np.zeros(3), np.diag([.5, .25, .25])*reserve*.0235**2)
        # The V4 wheel proxy includes the output pulley. Allocate its shaft
        # explicitly and retain only the remaining mass as a thin rim.
        rim = wheel.find('inertial')
        old = float(rim.get('mass'))
        require(old > parts[W][0], 'shaft exceeds wheel budget')
        factor = (old - parts[W][0])/old
        rim.set('mass', str(old*factor))
        rim.set('diaginertia', vector(np.fromstring(rim.get('diaginertia'), sep=' ')*factor))
        end = ET.SubElement(wheel, 'body', name=n+'_output')
        transfer(end, W, wheel_pos, np.eye(3))
        for j, name, parent, pos, origin, rot, (a, b) in (
            (D, 'input', body, hip, np.zeros(3), np.eye(3), coeff[0]),
            (E, 'shaft', upper, knee, lower_pos, flip, coeff[1])):
            key = n+'_'+name
            rotor = ET.SubElement(parent, 'body', name=key, pos=vector(pos))
            ET.SubElement(rotor, 'joint', axis='-1 0 0', name=key)
            transfer(rotor, j, origin, rot)
            # rotor = a*(pi - hip) - b*spin. Use the V4 joint zeros.
            line = ET.SubElement(tendon, 'fixed', name=key)
            for joint, weight in ((key, 1.), (n+'_hip', a), (n+'_spin', b)):
                if weight:
                    ET.SubElement(line, 'joint', joint=joint, coef=str(weight))
            ET.SubElement(eq, 'tendon', tendon1=key, name=key+'_relation',
                          polycoef=f'{a*np.pi} 1 0 0 0', solref='.002 1',
                          solimp='.9999 .9999 .00001')
    model = mj.MjModel.from_xml_string(ET.tostring(tree.getroot(), encoding='unicode'))
    q = model.qpos0.copy()
    q[:7] = REF['qpos'][:7]
    for n in NAMES:
        for suffix, value in zip(('hip', 'knee', 'spin', 'input', 'shaft'),
                                 (RIDE, np.pi-2*RIDE, 0., *(coeff[:, 0]*(np.pi-RIDE)))):
            q[model.joint(n+'_'+suffix).qposadr[0]] = value
    state = mj.MjData(model)
    state.qpos[:] = q
    mj.mj_forward(model, state)
    require(state.ne == 12 and np.max(abs(state.efc_pos[:state.ne])) < 1e-8,
            'gears disagree at the initial pose')
    return model, q


class FourCorner(StandingPlant):
    """All six V126 inertials per corner with the unchanged V4 wheel-side law."""
    def __init__(self, data, trial, profile, *, keep_hip=True):
        self.data, self.keep_hip = data, keep_hip
        super().__init__(trial, profile=profile)

    def _build(self):
        m, q = mount(fixture_tree(self.case, self.p, self.dt), self.data, self.keep_hip)
        # Joint and fixed-tendon errors are linear in the current coordinates.
        # After mj_step the constraint cache still describes the pre-step pose.
        self.rows = np.zeros((12, m.nq))
        self.offset = np.zeros(12)
        for i, n in enumerate(NAMES):
            h, k, w, u, v = [m.joint(n+'_'+key).qposadr[0]
                             for key in ('hip', 'knee', 'spin', 'input', 'shaft')]
            self.rows[3*i, [h, k]] = (2., 1.)
            self.offset[3*i] = np.pi
            for j, (rotor, (a, b)) in enumerate(zip((u, v), self.data[1]), 1):
                self.rows[3*i+j, [h, w, rotor]] = (a, b, 1.)
                self.offset[3*i+j] = a*np.pi
        return m, q

    def reset(self, seed=None):
        self.peak_residual = 0.
        return super().reset(seed)

    def _forces(self):
        super()._forces()
        self._measure_gears()

    def _measure_gears(self):
        residuals = self.rows @ self.d.qpos - self.offset
        self.peak_residual = max(self.peak_residual, float(abs(residuals).max()))

    def step(self, command, *, admit_substep=None):
        obs = super().step(command, admit_substep=admit_substep)
        self._measure_gears()
        return obs


def height(lib, data, step, force, keep_hip=True, *, assist=0.):
    trial = Trial(force_N=force, physics_s=step)
    profile = Profile(force_N=force, delay_ms=2 if force else 0, preload_shift_Nm=assist)
    sim = FourCorner(data, trial, profile, keep_hip=keep_hip)
    stats, _ = run(lib, trial, 'lqr', plant=sim)
    del stats['host']
    stats.update(mass_kg=float(sum(sim.m.body_mass)), peak_relation_rad=sim.peak_residual,
                 peak_guide_rad=sim.max_coupling, force_N=force, step_ms=1000*step,
                 hip_reserve=keep_hip, assist_Nm=assist, final_support_N=sim.contacts()[0].tolist())
    return stats


def fit_assist(lo, hi):
    """Use only the first loaded neutral hold of two no-pulse diagnostic runs."""
    for trial in (lo, hi):
        require(not trial['veto'] and trial['force_N'] == 0 and trial['hip_reserve']
                and trial['holds'][0]['target_mm'] == 0, 'need supported neutral positions')
    z0, z1 = (t['holds'][0]['z_from_reset_mm'] for t in (lo, hi))
    a0, a1 = (t['assist_Nm'] for t in (lo, hi))
    require(lo['step_ms'] == hi['step_ms'] and a0 < a1 and z0 <= 0 <= z1 and z1 > z0,
            'need a nondegenerate bracket at one integration step')
    return a0 - z0*(a1-a0)/(z1-z0)


def unloading(data, step, corner, lift_N):
    sim = FourCorner(data, Trial(force_N=0., physics_s=step), Profile(delay_ms=0, force_N=0.))
    truth, forces = [], []

    def sample(plant, index):
        sample_ms(plant, index, lambda t, f: forces.append(f))
        return True

    for tick in range(-200, 200):
        loads, other = sim.contacts()
        require(not other, 'unexpected non-wheel contact')
        if tick >= 0:
            truth.append(loads)
        sim.d.xfrc_applied[sim.wheels[corner], 2] = lift_force(tick, lift_N)
        sim.step(NEUTRAL, admit_substep=sample)
    truth = np.asarray(truth)
    inputs = np.asarray(forces[995:])
    results = {k: score(predict(inputs, corner, PROFILES[k]), truth) for k in ('nominal','bias')}
    return dict(step_ms=step*1000, wheel=NAMES[corner], lift_N=lift_N,
                min_wheel_N=truth.min(axis=0).tolist(), peak_relation_rad=sim.peak_residual,
                **results)


def report(path, mode):
    data = corner_data(path, mode)
    lib = compile_host()
    heights, contacts = [], []
    for step in (.001, .0005):
        for force, reserve in ((0., True), (150., True), (400., True), (0., False)):
            heights.append(height(lib, data, step, force, reserve))
        for index in range(4):
            for lift in ((200,) if index < 2 else (200, 240)):
                contacts.append(unloading(data, step, index, lift))
    # Fit once at 1 ms. Keep that value for both pulse checks. Never apply it
    # to the primary trials, the alternate mass case or the shared controller.
    hi = height(lib, data, .001, 0., assist=4.)
    estimate = fit_assist(heights[0], hi)
    check = [height(lib, data, s, 150., assist=estimate) for s in (.001, .0005)]
    return dict(mode=mode, sha256=data[2], height=heights, unloading=contacts,
                sensitivity=dict(initial_z_mm=[t['holds'][0]['z_from_reset_mm']
                                               for t in (heights[0], hi)],
                                 interpolated_assist_Nm=estimate, checks=check))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--mode', choices=RATIOS, required=True)
    args = parser.parse_args()
    print(json.dumps(report(args.archive, args.mode), indent=2, allow_nan=False))
