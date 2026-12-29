"""Measure the Dec 28 chassis and V127 bellcrank, then screen folded travel.

Run python -B -m cad.suspension CHASSIS.zip DYNAMIC.zip on the inspected
URDF/OBJ exports. JSON uses mm, degrees, N and N m. The cable is planar,
inextensible and frictionless. Its path and the optional mirrored-knee
check are hypotheses, not collision certification or hardware limits.
"""
import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np

from cad.assembly_dynamics import frames, turn, xyz
from cad.assembly_import import require
from cad.f03 import R, SHIFT, V127_XML


CHASSIS_XML = 'b47c729fc3d50e1830ac4ee343fc36b05cbbf18f2981c0ed41a8042a49f47044'
HALF_BASE = 349.25
COIL = 'Coil_Spring__Ridefox_803_04_152_or_803_04_154_'
ROPE = 'FR_Rope__cosmetic___1_8__7x19_'
CAP = '_25mm_Shoulder_Bolt__JLCMC_EDLP_J9_B1_d16_L25_'
IDLER = 'Rope_Pulley__copy__3'
TUBE = '_20x20mm_Box_Tube'
END = 'Slider_Block__copy__max_compression_'
TAB = 'Bellcrank_Tab'


@dataclass(frozen=True)
class Spring:
    sku: str
    lb_in: int
    free_mm: float
    travel_mm: float

    @property
    def rate(self):
        return self.lb_in * 4.4482216152605 / 25.4


# FOX black steel catalog, marked travel is not measured coil bind.
SPRINGS = (Spring('803-04-154', 300, 6.126*25.4, 3.24*25.4),
           Spring('803-04-152', 700, 6.402*25.4, 2.80*25.4))


@dataclass(frozen=True)
class Route:
    # FR coordinates relative to hip, +Y aft and +Z up, measured at H=0.
    pin_y: float
    pin_z: float
    pulley_y: float
    pulley_z: float
    radius: float
    seat: float
    cap_gap: float
    slider_span: float

    @property
    def turnover(self):
        """First radial tangent from the pin to the observed side of the idler."""
        return (math.atan2(self.pin_z, self.pin_y) - math.atan2(self.pulley_z, self.pulley_y)
                - math.asin(self.radius / math.hypot(self.pulley_y, self.pulley_z))) % math.tau

    def cable(self, h):
        """Free span plus first wrap and dL/dH (mm/rad), H in radians."""
        if not math.isfinite(h) or not -.001 <= h <= math.pi/3 + .001:
            raise ValueError('outside the 0 to 60 degree diagnostic branch')
        s, c = math.sin(h), math.cos(h)
        y, z = self.pin_y*c + self.pin_z*s, self.pin_z*c - self.pin_y*s
        u, v = y - self.pulley_y, z - self.pulley_z
        d = math.hypot(u, v)
        require(d > self.radius, 'no cable tangent')
        a = math.atan2(v, u) % math.tau - math.acos(self.radius/d)
        require(math.pi/2 <= a < 3*math.pi/2, 'cable has left the observed wrap')
        length = math.sqrt(d*d - self.radius**2) + self.radius*(a - math.pi/2)
        # The moving contact point cancels the arc derivative. Project the
        # pin velocity onto the tangent pointing from pulley to pin.
        return length, -z*math.sin(a) - y*math.cos(a)

    def extension(self, h):
        """Slider motion toward midplane from the CAD pose, winch held (mm)."""
        return (self.cable(0.)[0] - self.cable(h)[0])/2

    def evaluate(self, h, spring, takeup):
        """Taut continuation and unilateral force with positive winch take-up in mm."""
        require(math.isfinite(takeup), 'invalid winch setting')
        delta = self.extension(h) - takeup/2
        compression = spring.free_mm - self.seat - delta
        force = max(compression, 0.) * spring.rate
        # q_fixture = pi - H. Positive extension assistance has negative q torque.
        torque = force * self.cable(h)[1] / 2000
        return dict(slider_mm=delta, compression_mm=compression,
                    cap_gap_mm=self.cap_gap-delta, force_N=force,
                    support_Nm=-torque, marked_margin_mm=spring.travel_mm-compression,
                    slider_margin_mm=self.slider_span+delta)


def zero(fn, left, right):
    """Bisect a bracket on a single continuous branch."""
    f = fn(left)
    if f == 0:
        return left
    require(f*fn(right) <= 0, 'missing root bracket')
    for _ in range(55):
        m = .5*(left+right)
        if f*fn(m) > 0:
            left = m
        else:
            right = m
    return right


def meshes(path, leg):
    """Resolve selected OBJ faces in the locked assembly frame, retaining instances."""
    wanted = {TAB, 'Femur_Sideplate', 'Chassis_Mounting_Plate', 'Input_Leg_Pulley',
              'Input_Drive_Pulley'} if leg else {
        TAB, IDLER, ROPE, 'Slider_Block', END, 'Spring_Backplate', CAP, TUBE,
        COIL, 'Leg_Belt', 'Drive_Belt', 'Bronze_Pin_Shaft', 'Right_Panel'}
    result = defaultdict(list)
    with ZipFile(path) as archive:
        name, = [n for n in archive.namelist() if n.endswith('.urdf')]
        xml = archive.read(name)
        expected = V127_XML if leg else CHASSIS_XML
        require(hashlib.sha256(xml).hexdigest() == expected, 'uninspected URDF revision')
        tree = ET.fromstring(xml)
        pose = frames(tree.findall('joint'), {l.get('name') for l in tree.findall('link')},
                      defaultdict(float), defaultdict(float))
        for link in tree.findall('link'):
            p, rot, _, _ = pose[link.get('name')]
            for view in link.findall('visual'):
                mesh = view.find('geometry/mesh')
                key = mesh.get('filename').removeprefix('package://')
                label = Path(key).stem
                if label not in wanted:
                    continue
                require(mesh.get('scale') == '1 1 1', 'unexpected scale')
                attrs = view.find('origin').attrib
                origin = p + rot @ xyz(attrs, 'xyz')
                axes = rot.copy()
                for axis, a in zip(np.eye(3)[::-1], xyz(attrs, 'rpy')[::-1]):
                    axes = axes @ turn(axis, a)
                if leg:
                    axes, origin = R @ axes, R @ origin + SHIFT
                faces = {}
                # Onshape names each CAD face with a separate OBJ object.
                for i, block in enumerate(archive.read(key).split(b'\no ')):
                    rows = [line.split()[1:4] for line in block.splitlines() if line.startswith(b'v ')]
                    if rows:
                        faces[i] = 1000*(np.array(rows, float) @ axes.T + origin)
                result[label].append(faces)
    require(result.keys() == wanted, 'missing suspension geometry')
    return result


def circle(points, axes=(1, 2), tol=.003):
    yz = points[:, axes]
    c = np.linalg.lstsq(np.column_stack((2*yz, np.ones(len(yz)))),
                        np.sum(yz*yz, axis=1), rcond=None)[0][:2]
    r = np.linalg.norm(yz-c, axis=1)
    require(len(r) >= 10 and np.isfinite(r).all() and r.std() < tol, 'invalid cylindrical face')
    return c, float(r.mean())


def center(a):
    return (a.max(axis=0)+a.min(axis=0))/2


def points(faces):
    return np.concatenate(list(faces.values()))


def bores(tab, hip):
    centers = []
    for face in tab.values():
        if np.ptp(face[:, 0]) < .1 or len(face) < 10:
            continue
        try:
            c, r = circle(face)
        except ValueError:
            continue
        # Ignore the separate 35.0 mm keying hole present only on V127.
        radius = np.linalg.norm(c-hip)
        if (min(abs(r-1.4), abs(r-1.7)) < .003 and
                min(abs(radius-r0) for r0 in (35.2, 37., 47.02)) < .05):
            centers.append(c)
    require(len(centers) == 8, 'expected eight locating bores')
    return np.array(sorted(centers, key=lambda v: v[0]))


def ring(faces, hip):
    """Find twenty panel or mating-plate bores and check the mounting axis."""
    holes = []
    for face in faces.values():
        if np.ptp(face[:, 0]) < .5 or len(face) < 10:
            continue
        try:
            p, r = circle(face, tol=.005)
        except ValueError:
            continue
        if 2.2 < r < 3.5 and np.linalg.norm(p-hip) < 84:
            holes.append(p)
    require(len(holes) == 20, 'expected twenty mounting holes')
    center_yz, radius = circle(np.array(holes), (0, 1))
    require(np.linalg.norm(center_yz-hip) < .002 and abs(radius-82.5) < .002,
            'hip axis or bolt pattern changed')
    local = np.array(holes)-hip
    return local[np.argsort(np.arctan2(local[:, 1], local[:, 0]))]


def measure(chassis, dynamic):
    """Validate registration independently of the station labels and nominal parts."""
    ch, leg = meshes(chassis, False), meshes(dynamic, True)
    tab, = ch[TAB]
    hip = np.array([-HALF_BASE, 0.])
    panel = ring(ch['Right_Panel'][0], hip)
    mount = ring(leg['Chassis_Mounting_Plate'][0], np.zeros(2))
    registration = np.linalg.norm(panel-mount, axis=1).max()
    require(registration < .005, 'mounting patterns disagree')
    err = np.linalg.norm(bores(tab, hip)-hip-bores(leg[TAB][0], 0.), axis=1).max()
    require(err < .002, 'bellcrank clocking changed')
    pin, bore = circle(tab[26])
    hole, _ = circle(leg[TAB][0][26])
    pin_center, _ = circle(ch['Bronze_Pin_Shaft'][0][7])
    require(abs(bore-7.9) < .001 and np.linalg.norm(pin-hip-hole) < .002 and
            np.linalg.norm(pin_center-pin) < .002, 'terminal registration changed')
    pulley, _ = circle(ch[IDLER][0][11])
    rope = ch[ROPE][0]
    top, cable_r = circle(rope[4], (0, 2))
    require(abs(cable_r-1.5875) < .002 and np.linalg.norm(center(rope[1])[1:]-pin) < .01,
            'rope does not start on the pin')
    # The rope end face normal fixes the side of the tangent independently.
    start = rope[1] - rope[1].mean(axis=0)
    normal = np.linalg.svd(start, full_matrices=False)[2][-1]
    normal *= np.sign(normal[2])
    tangent_distance = np.linalg.norm(np.cross(normal, np.r_[0., pulley-pin]))
    require(normal[1] > 0 and abs(tangent_distance - (top[1]-pulley[1])) < .01,
            'first tangent inconsistent with cable mesh')
    spans = [float(np.ptp(rope[i][:, 1])) for i in (8, 12)]
    require(np.allclose(spans, [129.1, 180.1], atol=.01) and
            all(abs(rope[i][:, 1].max()+28.9) < .01 for i in (8, 12)), 'return path changed')
    cap = ch[CAP][0][2]
    face = ch[TUBE][0][4]
    bolt, radius = circle(cap, (0, 1))
    require(face[:, 0].min() < bolt[0] < face[:, 0].max() and
            max(face[:, 2].min(), cap[:, 2].min()) < min(face[:, 2].max(), cap[:, 2].max())
            and np.ptp(face[:, 1]) < .001, 'cap does not face the tube')
    gap = face[:, 1].mean() - bolt[1] - radius
    slider = ch['Slider_Block'][0]
    seat = slider[4][:, 1].mean() - ch['Spring_Backplate'][0][19][:, 1].mean()
    span = center(points(slider))[1] - center(points(ch[END][0]))[1]
    route = Route(*(float(round(x, 3)) for x in (*list(pin-hip), *list(pulley-hip),
                  top[1]-pulley[1], seat, gap, span)))
    require(abs(math.hypot(*hole)-72) < .002 and abs(route.radius-14) < .002 and
            0 < route.turnover < math.pi/3 and 0 < gap < route.extension(route.turnover),
            'unexpected cable dimensions')
    offsets = []
    for belt, hub in [('Leg_Belt', 'Input_Leg_Pulley'), ('Drive_Belt', 'Input_Drive_Pulley')]:
        belt_x, = [c[0] for c in map(lambda b: center(points(b)), ch[belt]) if c[0]<0 and c[1]<0]
        offsets.append(float(belt_x-center(points(leg[hub][0]))[0]))
    require(abs(offsets[0]-offsets[1]) < .002, 'pulley planes disagree')
    mid_x = np.mean([center(points(t))[0] for t in leg[TAB]]) + np.mean(offsets)
    plate = max(map(points, leg['Femur_Sideplate']), key=lambda a: a[:, 1].max())
    return route, plate, dict(max_bore_error_mm=float(err), return_spans_mm=spans,
                              mounting_pattern_error_mm=float(registration),
                              rope_tangent_distance_mm=float(tangent_distance),
                              hip_x_from_belts_mm=offsets, tab_minus_rope_x_mm=float(mid_x-top[0]),
                              coil_span_mm=float(np.ptp(points(ch[COIL][0])[:, 1])))


def mirror_gap(plate, h):
    """Equal H, equal lateral station, rear leg reflected about the chassis midplane."""
    reach = plate[:, 1]*math.cos(h) + plate[:, 2]*math.sin(h)
    return float(2*(HALF_BASE - reach.max()))


def screen(route, plate):
    limit = zero(lambda a: route.extension(a) - route.cap_gap, 0., route.turnover)
    touch = zero(lambda a: mirror_gap(plate, a), 0., math.pi/3)
    return dict(turnover_deg=math.degrees(route.turnover),
                fixed_length_contact_deg=math.degrees(limit),
                mirrored_touch_deg=math.degrees(touch),
                takeup_to_clear_at_turnover_mm=2*(route.extension(route.turnover)-route.cap_gap),
                samples=[dict(H_deg=h, span_wrap_mm=route.cable(a)[0],
                              arm_mm=-route.cable(a)[1], mirror_gap_mm=mirror_gap(plate, a),
                              unwound=[route.evaluate(a, spring, 0.) for spring in SPRINGS])
                         for h in (0., 10., 15., 20., 25.49, 27.5, 28.5, 30., 30.34, 32., 40., 60.)
                         for a in [math.radians(h)]])


def report(chassis, dynamic):
    route, plate, evidence = measure(chassis, dynamic)
    return dict(scope='FR geometric screen, no approved motion interval',
                chassis_xml=CHASSIS_XML, dynamic_xml=V127_XML, route_mm=asdict(route),
                geometry=evidence, springs=[asdict(s) for s in SPRINGS], **screen(route, plate))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chassis', type=Path)
    parser.add_argument('dynamic', type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.chassis, args.dynamic), indent=2, allow_nan=False))
