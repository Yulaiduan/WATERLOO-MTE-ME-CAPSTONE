"""Inspect the F03 snapshot using python -B -m cad.f03 DYNAMIC.zip.

Convert the trusted folded export to six provisional rigid groups. Output
uses SI unless labeled. Onshape bearing properties replace the export's
unit-density placeholders. V127 includes the A06 CAD mate interval. No
physical stops, belt compliance or actuation have been validated.
"""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

import numpy as np

from cad.assembly_dynamics import frames, xyz
from cad.assembly_import import distinct, read_inertial, require
from cad.assembly_trials import AXES, RATIOS, D, H, E, K, W
from cad.assembly_coupling import diagnose

# The correction is specific to this export. Recheck new material assignments,
# loop cuts and mate limits before applying it to a subsequent revision.
DYNAMIC_XML = '68e206fd65c246cb7ac75d36344e2f6a6e51d0a1b541bb97959cfbec79d171cf'
V127_XML = '6379c439ef2226bc2c2d60ff2f4445a546b19e0aa94cd31227cdab8c44ae66ef'
CAD_KG = 6.990115
GROUPS = {
    'fixed': ('root', 'chassis_mounting_plate'),
    D: ('input_drive_shaft',),
    H: ('_6816_2rs__80x100x10mm', 'femur_frontplate', '8mgt_896_12__25t_50t',
        '8mgt_896_21__50t_25t', 'bellcrank_tab_1', '_6905_2rs__25x42x9mm'),
    E: ('knee_drive_shaft',),
    K: ('knee__leg_pulley', '8mgt_896_12__30t_45t'),
    W: ('wheel_shaft',),
}
# Each row is raw mass (kg), raw transverse and axial inertia (kg m²),
# followed by Onshape mass (g) and centroidal inertias (g mm²).
BEARINGS = {
    '6004': (1.24279e-5, 1.82408e-9, 3.36869e-9, 69, 10127.395, 18703.115),
    '6806': (4.59030e-6, 7.82252e-10, 1.52940e-9, 27, 4601.181, 8995.886),
    '6807': (5.22784e-6, 1.14249e-9, 2.24500e-9, 32, 6993.251, 13741.791),
    '6810': (9.16815e-6, 3.88991e-9, 7.70965e-9, 52, 22062.831, 43727.689),
    '6816': (2.72878e-5, 2.81885e-8, 5.59522e-8, 150, 154950.878, 307566.725),
    '6903': (3.24662e-6, 2.54031e-10, 4.83228e-10, 20, 1564.896, 2976.801),
    '6905': (7.78696e-6, 1.21352e-9, 2.32843e-9, 47, 7324.473, 14053.756),
}
# SKU, center in folded source coordinates (mm), physical group.
LOCATIONS = (
    ('6905', 0, -67.930, H), ('6810', -296.3, -71.930, H),
    ('6807', 0, -30.072, 'fixed'), ('6807', 0, 66.358, 'fixed'),
    ('6903', -296.3, -12.786, H), ('6816', 0, 5., H),
    ('6806', -296.3, -42.644, E), ('6903', 0, -92.502, K),
    ('6004', -296.3, -119.574, K), ('6810', 0, -122.074, K),
)
R = np.array([[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]])
SHIFT = np.array([.029144, 0., 0.])


def combine(rows):
    """Mass, common-frame COM and centroidal tensor by parallel-axis transfer."""
    rows = list(rows)
    require(all(np.isfinite(m) and m > 0 and np.isfinite(c).all() and
                np.isfinite(I).all() and np.allclose(I, I.T, atol=1e-13)
                for m, c, I in rows), 'invalid rigid group')
    kg = sum(m for m, _, _ in rows)
    require(kg > 0, 'empty mass group')
    c = sum(m*x for m, x, _ in rows) / kg
    I = np.zeros((3, 3))
    for mass, center, tensor in rows:
        delta = center-c
        I += tensor + mass*((delta @ delta)*np.eye(3) - np.outer(delta, delta))
    eig = np.linalg.eigvalsh(I)
    require(eig[0] > 0 and eig[2] <= eig[0]+eig[1], 'infeasible combined inertia')
    return kg, c, I


def bearing_delta(sku, center):
    """Replace only the difference at each bearing center. The axle is source Y."""
    old, it, ia, grams, transverse, axial = BEARINGS[sku]
    t, a = transverse*1e-9-it, axial*1e-9-ia
    return grams*1e-3-old, center, np.diag([t, a, t])


def groups(tree, correct=True):
    """Resolve zero-pose frames first, then close each rigid group once."""
    links = distinct((l.get('name'), l) for l in tree.findall('link'))
    joints = tree.findall('joint')
    zero = {j.get('name'): 0. for j in joints}
    pose = frames(joints, links, zero, zero)
    owner = distinct((name, group) for group, members in GROUPS.items() for name in members)
    require(set(owner) == {n for n, l in links.items() if l.find('visual') is not None},
            'F03 moving groups changed')
    # Inspect the actual dynamic branch before imposing the reduced tree.
    knee = tree.find("joint[@name='revolute_1_5']/child").get('link')
    axle = tree.find("joint[@name='revolute_1_1']")
    require(axle.find('parent').get('link') == knee and
            axle.find('child').get('link') == 'wheel_shaft', 'axle outside tibia')
    for link, mesh in ((knee, 'Tibia_Backplate'), ('wheel_shaft', 'Wheel_Shaft')):
        require(any(Path(v.get('filename')).stem == mesh
                    for v in links[link].findall('visual/geometry/mesh')),
                'unexpected physical part on branch')
    by_group = {key: [] for key in GROUPS}
    remaining = list(LOCATIONS)
    for name, key in owner.items():
        pos, rot, _, _ = pose[name]
        m, c, I = read_inertial(links[name])
        by_group[key].append((m, pos + rot@c, rot@I@rot.T))
        for visual in links[name].findall('visual'):
            mesh = Path(visual.find('geometry/mesh').get('filename')).stem
            if '_2RS_' not in mesh:
                continue
            sku = mesh.split('_')[1]
            x = pos + rot @ xyz(visual.find('origin').attrib, 'xyz')
            match = [r for r in remaining if (sku, key) == (r[0], r[3])
                     and np.linalg.norm(x*1000-[r[1], r[2], 0.]) < .005]
            require(len(match) == 1, 'unmatched bearing station')
            remaining.remove(match[0])
            if correct:
                by_group[key].append(bearing_delta(sku, np.array([*match[0][1:3], 0.])*.001))
    require(not remaining, 'missing bearing')
    # Physical hinge axes are verified in the source frame. Belt and planar
    # helpers are used only to locate parts at zero, never as free slides.
    for idx, key in zip((3, 4, 6, 5, 1), (D, H, E, K, W)):
        joint = tree.find(f"joint[@name='revolute_1_{idx}']")
        child = joint.find('child').get('link')
        p, rot, _, _ = pose[child]
        axis = rot @ xyz(joint.find('axis').attrib, 'xyz')
        require(owner[child] == key and joint.get('type') == 'continuous'
                and np.linalg.norm(axis - [0, -1 if key == K else 1, 0]) < 2e-5
                and np.linalg.norm(p[[0, 2]] - [-.2963 if key in (E, K) else 0., 0.]) < 5e-6,
                'unexpected F03 hinge')
    return {key: combine(rows) for key, rows in by_group.items()}


def hip_mate(tree):
    """Recover the V127 A06 limit from its carrier, not the free upper hinge."""
    carrier = tree.find("joint[@name='revolute_1_2']")
    require(carrier is not None and carrier.get('type') == 'revolute'
            and carrier.find('parent').get('link') == 'root'
            and carrier.find('child').get('link') == '_6905_2rs__25x42x9mm',
            'expected the bounded V127 A06 carrier')
    origin = carrier.find('origin').attrib
    xyz0 = xyz(origin, 'xyz')
    rpy = xyz(origin, 'rpy')
    require(np.linalg.norm(xyz0 - [0., -.06343, 0.]) < 5e-6
            and np.linalg.norm(rpy - [-np.pi/2, 0., 0.]) < 1e-5
            and np.linalg.norm(xyz(carrier.find('axis').attrib, 'xyz') - [0., 0., 1.]) < 1e-6,
            'unexpected A06 pivot or axis')
    limit = carrier.find('limit')
    require(limit is not None, 'missing A06 bounds')
    bounds = [float(limit.attrib[k]) for k in ('lower', 'upper')]
    # The exporter writes -3.14159. The V127 mate dialog gives exactly -180°.
    require(np.allclose(bounds, [-np.pi, 0.], rtol=0., atol=3e-6), 'unreviewed A06 limits')
    return dict(joint=carrier.get('name'), exported_rad=bounds, mate_deg=[-180., 0.],
                folded_deg=[0., 180.], fixture_deg=[0., 180.])


def read_source(path):
    with ZipFile(path) as archive:
        name, = [n for n in archive.namelist() if n.endswith('.urdf')]
        data = archive.read(name)
    fingerprint = hashlib.sha256(data).hexdigest()
    require(fingerprint in (DYNAMIC_XML, V127_XML),
            'requires the inspected F03 Dynamic URDF. Review new exports before correction')
    tree = ET.fromstring(data)
    mate = hip_mate(tree) if fingerprint == V127_XML else None
    return tree, fingerprint, mate


def source(path):
    """Read the URDF tree of either inspected Dynamic archive."""
    return read_source(path)[0]


def reduction(path):
    """Bind the rigid groups and mate metadata to the same inspected input."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    tree, fingerprint, mate = read_source(path)
    parts = groups(tree)
    require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, 'archive changed')
    mass, com, inertia = combine(parts.values())
    require(abs(mass-CAD_KG) < .0001, 'unexpected F03 mass residual')
    require(np.linalg.norm(com*1000-[-111.750, -47.257, .331]) < .01, 'unexpected centroid')
    mapped = {k: (m, R@c + SHIFT, R@I@R.T) for k, (m, c, I) in parts.items()}
    return mapped, digest, tree, fingerprint, mate


def folded(path):
    """Return groups in the right-side simulation frame and input archive digest."""
    return reduction(path)[:2]


def normalized(parts, mate=None):
    """A hinge tree in the same folded frame used by the four-corner model."""
    require(set(parts) == set(GROUPS), 'incomplete F03 groups')
    tree = ET.Element('robot', name='F03_reduction')
    parents = {D: 'fixed', H: 'fixed', E: H, K: H, W: K}
    pivot = {j: np.array([0., .2963 if j in (E, K) else 0., 0.]) for j in parts}

    def vector(v):
        return ' '.join(str(float(x)) for x in v)

    for j in GROUPS:
        m, c, I = parts[j]
        body = ET.SubElement(tree, 'link', name='body_'+j)
        node = ET.SubElement(body, 'inertial')
        ET.SubElement(node, 'origin', xyz=vector(c-pivot[j]), rpy='0 0 0')
        ET.SubElement(node, 'mass', value=str(float(m)))
        ET.SubElement(node, 'inertia', **{'i'+'xyz'[a]+'xyz'[b]: str(float(I[a, b]))
                                          for a in range(3) for b in range(a, 3)})
        if j == 'fixed':
            continue
        joint = ET.SubElement(tree, 'joint', name=j, type='continuous')
        if j == H and mate is not None:
            joint.set('type', 'revolute')
            low, high = np.deg2rad(mate['folded_deg'])
            ET.SubElement(joint, 'limit', lower=str(low), upper=str(high))
        ET.SubElement(joint, 'parent', link='body_'+parents[j])
        ET.SubElement(joint, 'child', link='body_'+j)
        ET.SubElement(joint, 'origin', xyz=vector(pivot[j]-pivot[parents[j]]), rpy='0 0 0')
        ET.SubElement(joint, 'axis', xyz=vector(AXES[j]))
    return ET.tostring(tree)


def sweeps(parts, mate=None):
    """Evaluate carrier motion and a shaft-only counterexample on identical bodies."""
    modes = {'belt': RATIOS['belt'], 'cad': [(E, D, -.5), (K, H, 2.), (W, E, -2/3)]}
    tests = {}
    with TemporaryDirectory() as folder:
        path = Path(folder)/'reduction.zip'
        with ZipFile(path, 'w') as archive:
            archive.writestr('corner.urdf', normalized(parts, mate))
        for name, relations in modes.items():
            result = diagnose(path, hip=H, knee=K, wheel=W, drive=D,
                              expected_axes=AXES, relations=relations)
            del result['sha256']  # Identifies a temporary, generated ZIP.
            tests[name] = result
    return tests


def describe(group):
    m, c, I = group
    return dict(kg=m, com_mm=(1000*c).tolist(), centroidal_kg_m2=I.tolist())


def report(path):
    parts, digest, tree, fingerprint, mate = reduction(path)
    raw = combine(groups(tree, correct=False).values())
    corrected = combine([(m, R.T@(c-SHIFT), R.T@I@R) for m, c, I in parts.values()])
    moving = combine([parts[j] for j in (H, E, K, W)])
    cad_com = np.array([-111.750, -47.257, .331])
    cad_I = 1e-9*np.array([[3.241e7, -1.510e7, -354419.147],
                           [-1.510e7, 1.507e8, -468296.472],
                           [-354419.147, -468296.472, 1.604e8]])
    return dict(sha256=digest, urdf_sha256=fingerprint, hip_mate=mate,
                scope='F03 folded reduction, fixed mounting, no spring, tire or hard stops',
                modes={'belt': 'moving carriers', 'cad': 'shaft-only counterexample'},
                source_raw=describe(raw), source_corrected=describe(corrected),
                cad_kg=CAD_KG, residual_mg=(corrected[0]-CAD_KG)*1e6,
                com_error_mm=float(np.linalg.norm(1000*corrected[1]-cad_com)),
                max_tensor_error_kg_m2=float(np.max(abs(corrected[2]-cad_I))),
                folded_groups={k: describe(v) for k, v in parts.items()},
                hip_carried=describe(moving), **sweeps(parts, mate))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.archive), indent=2, allow_nan=False))
    except (OSError, BadZipFile, KeyError, ValueError, ET.ParseError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
