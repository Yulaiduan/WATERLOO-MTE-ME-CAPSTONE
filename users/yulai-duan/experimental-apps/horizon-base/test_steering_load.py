"""Run python -B -m unittest test_steering_load for offline contact diagnostics.

Check per-corner reactions (N, N m), yaw fractions and friction bounds
against mirrored V4 traces. These checks do not calibrate a physical tire.
"""
import math
import unittest

from steering_load import LoadProbe, compile_host, geometry, run, utilization


class TestSteeringLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib, cls.dim = compile_host(), geometry()
        cls.left = run(cls.lib, cls.dim, .0005, 1, .7, 1)['window']

    def test_ellipse_and_invalid_parameters(self):
        self.assertAlmostEqual(utilization(100, -42, 28, .7, .35), 1)
        self.assertEqual(utilization(100, 0, 0, .7, .35), 0)
        for invalid in (0, -1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                utilization(invalid, 0, 0, .7, .35)
            with self.assertRaises(ValueError):
                LoadProbe(.001, 'elliptic', lateral=.7, ratio=invalid)

    def test_mirrored_forces_and_moments(self):
        a = self.left
        b = run(self.lib, self.dim, .0005, -1, .7, 1)['window']
        self.assertGreater(a['drive_yaw_Nm'], 80)
        self.assertLess(a['lateral_yaw_Nm'], -80)
        for key in ('drive_yaw_Nm', 'lateral_yaw_Nm', 'actual_rad_s'):
            self.assertAlmostEqual(a[key], -b[key], delta=.0001)
        for wheel, mirror in zip(('FL', 'FR', 'RL', 'RR'), ('FR', 'FL', 'RR', 'RL')):
            fl, fr = a['corners'][wheel], b['corners'][mirror]
            self.assertLess(fl['forward_N'] * fl['reaction_Nm'], 0)
            self.assertLess(fl['peak_use'], .71)
            self.assertEqual(fl['fraction_at_limit'], 0)
            for key in ('normal_N', 'forward_N', 'reaction_Nm', 'left_N'):
                sign = -1 if key == 'left_N' else 1
                self.assertAlmostEqual(fl[key], sign * fr[key], delta=.001)

    def test_solver_sensitivity_with_fixed_friction(self):
        coarse = run(self.lib, self.dim, .001, 1, .7, 1)['window']
        stiff = run(self.lib, self.dim, .001, 1, .7, 4)['window']
        self.assertAlmostEqual(coarse['overall_fraction'], self.left['overall_fraction'], delta=.0001)
        self.assertLess(stiff['overall_fraction'], .30 * coarse['overall_fraction'])
        self.assertLess(stiff['mean_abs_contact_lateral_m_s'], .30 * coarse['mean_abs_contact_lateral_m_s'])
        self.assertLess(stiff['max_spin_error_Nm'], 1e-7)
        self.assertAlmostEqual(stiff['lateral_to_longitudinal_R'], 1)

    def test_front_reaches_limit_first(self):
        turns = run(self.lib, self.dim, .0005, 1, .35, 1)['window']
        for wheel in ('FL', 'FR'):
            self.assertGreater(turns['corners'][wheel]['fraction_at_limit'], .90)
        for wheel in ('RL', 'RR'):
            self.assertEqual(turns['corners'][wheel]['fraction_at_limit'], 0)
        self.assertAlmostEqual(turns['lateral_to_longitudinal_R'], 4)

    def test_saturated_and_vetoed_trials(self):
        loose = run(self.lib, self.dim, .0005, 1, .07, 1)['window']
        self.assertAlmostEqual(loose['lateral_to_longitudinal_R'], 100)
        for corner in loose['corners'].values():
            self.assertEqual(corner['fraction_at_limit'], 1.)
        stopped = run(self.lib, self.dim, .0005, 1, .35, 4)
        self.assertEqual(stopped['reason'], 'support')
        self.assertIsNone(stopped['window'])


if __name__ == '__main__':
    unittest.main()
