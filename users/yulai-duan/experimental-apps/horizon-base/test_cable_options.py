"""Run python -B -m unittest test_cable_options for offline route checks.

Checks analytic extrema, torque and contact against mm/radian fixtures and a
dense sweep. Standard-library pass/fail only, no hardware or fit evidence.
"""
from math import degrees, pi, radians
import unittest

from cad.cable_options import FIRST, Path, align, options, screen


class CableOptions(unittest.TestCase):
    def test_turnover_and_original_pin_pose(self):
        routes = options()
        self.assertAlmostEqual(degrees(routes['exported'].turnover), 30., places=4)
        self.assertAlmostEqual(degrees(routes['previous'].turnover), 54.58765, places=4)
        self.assertAlmostEqual(align(FIRST[1], pi/3).y, 32.67855, places=4)
        self.assertAlmostEqual(routes['exported'].length(0.), routes['intended'].length(pi/3))
        for path in routes.values():
            self.assertAlmostEqual(path.tangent(path.turnover)[2], 0.)

    def test_virtual_work(self):
        step = 1.e-6
        for path in options().values():
            for h in map(radians, range(1, 90)):
                if path.tangent(h)[0] > 0:
                    arm = (path.length(h-step) - path.length(h+step))/(2*step)
                    self.assertAlmostEqual(arm, path.tangent(h)[2], delta=1.e-6)

    def test_extrema_against_grid(self):
        for path in options().values():
            data = screen(path)
            grid = [path.tangent(radians(i/10)) for i in range(901)]
            for key, values in [('wrap_deg', [degrees(w) for w, _, _ in grid]),
                                ('arm_mm', [m for _, _, m in grid[:601]])]:
                if key in data:
                    lo, hi = data[key]
                    self.assertLessEqual(lo, min(values) + 1.e-9)
                    self.assertGreaterEqual(hi, max(values) - 1.e-9)
                    self.assertAlmostEqual(lo, min(values), delta=1.e-4)
                    self.assertAlmostEqual(hi, max(values), delta=1.e-4)

    def test_lost_wrap_and_invalid_idlers(self):
        rotated = options()['rotated']
        self.assertAlmostEqual(degrees(rotated.exit_angle), 22.213, places=3)
        self.assertNotIn('ride_assist_Nm', screen(rotated))
        with self.assertRaisesRegex(ValueError, 'wrap'):
            rotated.length(pi/6)
        for path in (Path(0., 72.), Path(150., 103.5)):
            with self.assertRaises(ValueError):
                screen(path)

    def test_preload_and_tackle(self):
        routes = options()
        for key, assist in [('intended', 80.22553), ('level', 74.68710), ('lower', 76.08418)]:
            data = screen(routes[key])
            self.assertGreater(data['arm_mm'][0], 57.)
            self.assertGreater(data['signed_compression_mm'][0], 0.)
            self.assertAlmostEqual(data['ride_assist_Nm'], assist, places=4)
        self.assertEqual(screen(routes['exported'])['ride_assist_Nm'], 0.)
        self.assertLess(screen(routes['previous'])['signed_compression_mm'][0], 0.)
