"""Screen alternative front-right idlers with python -B -m cad.cable_options.

Standard library only. Inputs are the rounded CAD dimensions (mm) below and
assumed crank phase, spring and preload. JSON gives angles in degrees, lengths
in mm and assist in N m. This planar calculation cannot establish fit or load
capacity. A lost first wrap invalidates the assumed rope path.
"""
from dataclasses import dataclass
import json
from math import acos, asin, atan2, cos, degrees, hypot, pi, sin, sqrt, tau


# Front-right hip origin, +Y aft and +Z up. See context/cable-options.md.
PIN = (-55.065, 46.388)
FIRST = (-22.555, 103.500)
SECOND = (157.250, 103.500)
RADIUS = 14.0
CRANK = hypot(*PIN)
ANGLE = atan2(PIN[1], PIN[0])
RATE = 300 * 4.4482216152605 / 25.4  # N/mm at spring
PRELOAD = 13.5  # mm at H = 90 degrees


@dataclass(frozen=True)
class Path:
    y: float
    z: float
    phase: float = 0.0  # radians added to the exported crank

    @property
    def exit_angle(self):
        # Upper external tangent between equal pitch circles.
        dy, dz = SECOND[0] - self.y, SECOND[1] - self.z
        if dy <= 0 or hypot(dy, dz) <= 2*RADIUS:
            raise ValueError('invalid downstream idler separation')
        return atan2(dz, dy)

    @property
    def turnover(self):
        """H in radians where the tangent extends along the crank outward."""
        d = hypot(self.y, self.z)
        if d <= CRANK + RADIUS:
            raise ValueError('idler intersects crank sweep')
        return ANGLE + self.phase - atan2(self.z, self.y) - asin(RADIUS/d)

    def extrema(self):
        """Interior candidates for signed arm and wrap on this tangent."""
        # At a stationary wrap the pin lies on a radius parallel to the
        # contact normal. Projecting the idler onto it gives +/- crank - r.
        gamma, d = atan2(self.z, self.y), hypot(self.y, self.z)
        for arm, offset in ((CRANK, 0.), (-CRANK, pi)):
            normal = gamma + acos((arm - RADIUS)/d)
            yield (ANGLE + self.phase - normal + offset) % tau

    def tangent(self, h):
        """Signed clockwise wrap (rad), straight span and signed arm (mm)."""
        angle = ANGLE + self.phase - h
        y, z = CRANK*cos(angle), CRANK*sin(angle)
        dy, dz = y - self.y, z - self.z
        d = hypot(dy, dz)
        if d <= RADIUS:
            raise ValueError('no tangent to first idler')
        normal = atan2(dz, dy) % tau - acos(RADIUS/d)
        wrap = normal - pi/2 - self.exit_angle
        return wrap, sqrt(d*d - RADIUS**2), y*cos(normal) + z*sin(normal)

    def length(self, h):
        """Only the span and first wrap change with H at a fixed winch."""
        wrap, span, _ = self.tangent(h)
        if not 0 < wrap < pi:
            raise ValueError('lost observed wrap branch')
        return span + RADIUS*wrap


def align(z, h):
    """Keep the exported crank. Solve for idler Y at outward dead center H."""
    angle = ANGLE - h
    return Path((z*cos(angle) + RADIUS)/sin(angle), z)


def options():
    y, z = FIRST
    b = pi/3
    return {
        'exported': Path(y, z),
        'intended': Path(y, z, b),
        'previous': Path(-y, z),
        'rotated': Path(y*cos(b) + z*sin(b), z*cos(b) - y*sin(b)),
        'lower': align(95., pi/2),
        'level': align(z, pi/2),
    }


def screen(path):
    """Check contact to the preload reference and assistance over H=0..60."""
    critical = (path.turnover, *path.extrema())
    poses = [0., pi/6, pi/3, pi/2] + [h for h in critical if 0 < h < pi/2]
    wraps = [degrees(path.tangent(h)[0]) for h in poses]
    result = dict(first_yz_mm=[path.y, path.z], phase_deg=degrees(path.phase),
                  exit_deg=degrees(path.exit_angle), turnover_deg=degrees(path.turnover),
                  wrap_deg=[min(wraps), max(wraps)])
    if min(wraps) <= 0 or max(wraps) >= 180:
        return dict(**result, status='lost first wrap')
    reference = path.length(pi/2)

    travel = [h for h in poses if h <= pi/3]
    arms = [path.tangent(h)[2] for h in travel]

    def spring(h):
        return PRELOAD + (path.length(h) - reference)/2

    compression = [spring(h) for h in travel]
    ride_arm = path.tangent(pi/6)[2]
    return dict(**result, status='planar tangent only',
                arm_mm=[min(arms), max(arms)], ride_arm_mm=ride_arm,
                signed_compression_mm=[min(compression), max(compression)],
                ride_assist_Nm=max(0., spring(pi/6))*RATE*ride_arm/2000)


if __name__ == '__main__':
    print(json.dumps(dict(turnover_at_60_y_mm=align(FIRST[1], pi/3).y,
                          routes={k: screen(p) for k, p in options().items()}),
                     indent=2, allow_nan=False))
