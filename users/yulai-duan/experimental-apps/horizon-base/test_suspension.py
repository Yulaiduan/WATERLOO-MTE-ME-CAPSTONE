"""Run python -B -m unittest test_suspension on the offline cable model.

Use nominal mm and SI fixtures for kinematics, load, energy and stop checks.
No private inputs are required. This does not validate an installed corner.
"""
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np

from cad.suspension import SPRINGS, Route, circle, meshes, mirror_gap, screen, zero
from cad.suspension_trials import (CablePlant, EndOfTravel, Profile, Trial,
                                   load_boundaries, optimistic_limit, servo_limit,
                                   static_load, wrap_check)
from test_f03_trials import data, fixture


R = Route(-55.065, 46.388, -22.555, 103.5, 14., 162.6, 6.9, 82.296)
PLATE = np.array([[-48.571, 376.224, 38.341], [-48., 345., 3.]])


class CableGeometry(unittest.TestCase):
    def test_measured_side_of_idler(self):
        self.assertAlmostEqual(R.cable(0)[0], 81.95994, places=5)
        self.assertAlmostEqual(R.cable(math.pi/6)[0], 59.85071, places=5)
        self.assertAlmostEqual(math.degrees(R.turnover), 30., places=4)
        self.assertAlmostEqual(R.cable(R.turnover)[1], 0., places=9)
        self.assertLess(R.cable(math.radians(27.5))[1], -9.7)
        self.assertGreater(R.cable(math.radians(30.34))[1], 1.3)

    def test_wrapped_tendon(self):
        rows = wrap_check(R)
        self.assertEqual(rows['poses'], 241)
        self.assertLess(rows['max_arm_mm'], 1.e-7)

    def test_arm_vs_difference(self):
        eps = 1.e-6
        for h in np.linspace(0., math.pi/3, 121):
            difference = (R.cable(h+eps)[0]-R.cable(h-eps)[0])/(2*eps)
            self.assertAlmostEqual(difference, R.cable(h)[1], places=5)

    def test_virtual_work_and_sign(self):
        eps = 1.e-6
        for spring in SPRINGS:
            for h in np.deg2rad([0., 15., 29., 35., 50.]):
                def energy(a):
                    x = R.evaluate(a, spring, 60.)['compression_mm']
                    return spring.rate*x*x/2000
                demand = (energy(h-eps) - energy(h+eps))/(2*eps)
                self.assertAlmostEqual(demand, R.evaluate(h, spring, 60.)['support_Nm'], places=5)

    def test_loose_cable_does_not_push(self):
        for spring in SPRINGS:
            r = R.evaluate(math.radians(27.5), spring, 0.)
            self.assertLess(r['compression_mm'], 0.)
            self.assertEqual(r['force_N'], 0.)
            self.assertLess(r['cap_gap_mm'], 0.)
        self.assertAlmostEqual(R.evaluate(0., SPRINGS[1], 0.)['compression_mm'], .0108)

    def test_two_return_legs(self):
        x = R.evaluate(.2, SPRINGS[0], 45.)
        y = R.evaluate(.2, SPRINGS[0], 55.)
        self.assertAlmostEqual(y['compression_mm']-x['compression_mm'], 5.)
        self.assertAlmostEqual(y['cap_gap_mm']-x['cap_gap_mm'], 5.)
        self.assertAlmostEqual(y['force_N'] - x['force_N'], 5*SPRINGS[0].rate)

    def test_conditional_contact(self):
        r = screen(R, PLATE)
        self.assertAlmostEqual(r['fixed_length_contact_deg'], 13.24822, places=4)
        self.assertAlmostEqual(r['mirrored_touch_deg'], 28.373, places=2)
        self.assertAlmostEqual(r['takeup_to_clear_at_turnover_mm'], 8.30923, places=4)
        self.assertLess(mirror_gap(PLATE, math.radians(27.5)), 0.)
        self.assertGreater(mirror_gap(PLATE, math.radians(30.)), 0.)

    def test_reject_unverified_or_ambiguous_geometry(self):
        for h in (-.1, math.nan, math.pi/2):
            with self.assertRaises(ValueError):
                R.cable(h)
        with self.assertRaises(ValueError):
            zero(lambda a: a*a+1, 0., 1.)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'unused.zip'
            with ZipFile(path, 'w') as z:
                z.writestr('test.urdf', '<robot/>')
            for kind in (False, True):
                with self.assertRaisesRegex(ValueError, 'revision'):
                    meshes(path, kind)

    def test_fit_circle(self):
        a = np.linspace(.1, 2.7, 51)
        v = np.c_[a, 3.*np.cos(a)+7., 3.*np.sin(a)-2.]
        out, radius = circle(v)
        np.testing.assert_allclose(out, [7., -2.])
        self.assertAlmostEqual(radius, 3.)
        v[0, 1] += .5
        with self.assertRaises(ValueError):
            circle(v)


class InstalledLoad(unittest.TestCase):
    def test_actuator_sign_and_no_original_bias(self):
        sim = CablePlant(data('belt'), Trial(), Profile(), R, SPRINGS[1], 20.)
        self.assertAlmostEqual(sim.min_x, 20.)
        self.assertAlmostEqual(sim.max_x, 20.)
        h = np.deg2rad([5., 25., 30., 35.])
        expected = [-R.evaluate(a, SPRINGS[1], sim.takeup)['support_Nm'] for a in h]
        np.testing.assert_allclose(sim.support(np.pi-h), expected, atol=1.e-10)
        self.assertLess(expected[1], 0.)
        self.assertGreater(expected[3], 0.)

    def test_branch_ends_before_force_extrapolation(self):
        sim = CablePlant(data('belt'), Trial(), Profile(), R, SPRINGS[1], 20.)
        sim.d.qpos[sim.hq[0]] = math.pi+.0001
        with self.assertRaises(EndOfTravel):
            sim.observe(sim, 1)
        sim.reset()
        self.assertAlmostEqual(sim.travel()['hip_deg'][0], 30.)
        with self.assertRaises(ValueError):
            CablePlant(data('belt'), Trial(), Profile(), R, SPRINGS[1], 80.)

    def test_common_height_energy_check(self):
        sim = fixture('belt')
        q0 = sim.d.qpos.copy()
        for h in np.deg2rad([0., 10., 20., 30., 45.]):
            self.assertGreater(static_load(sim, h), 0.)
        np.testing.assert_array_equal(q0, sim.d.qpos)

    def test_static_command_ceiling(self):
        sim = fixture('belt')
        self.assertAlmostEqual(servo_limit(sim, 0.), sim.stall[0])
        self.assertAlmostEqual(servo_limit(sim, math.pi/6), math.radians(4)*350)
        self.assertAlmostEqual(servo_limit(sim, math.radians(34.)), 0.)
        self.assertLess(servo_limit(sim, math.radians(36.)), 0.)
        # Directly exercise the V4 PD servo at the most assisting allowed command.
        sim.target[:4] -= math.radians(4.)
        sim._forces()
        np.testing.assert_allclose(-sim.applied[:4], servo_limit(sim, math.pi/6))

    def test_mean_load_condition(self):
        sim = fixture('belt')
        # Set a diagnostic stall torque below the synthetic trim demand.
        sim.stall[:4] = static_load(sim, math.pi/6)-5.
        results = load_boundaries(R, sim)
        self.assertEqual(len(results), 6)
        for r in results:
            self.assertGreater(r['mean_stall_boundary_deg'], 0.)
            self.assertLess(r['mean_stall_boundary_deg'], 30.)
            self.assertAlmostEqual(r['mean_deficit_Nm'], 5., places=3)
            self.assertLessEqual(r['mean_servo_boundary_deg'], r['mean_stall_boundary_deg']+1.e-8)
            coil, = [s for s in SPRINGS if s.sku == r['sku']]
            self.assertLess(r['mean_servo_boundary_deg'], optimistic_limit(R, sim, coil))


if __name__ == '__main__':
    unittest.main()
