"""Run python -B -m unittest test_steering_isolation for offline V4 checks.

Exercise matched MuJoCo traces with dimensionless friction and N m s/rad
drive gains. Test steering fractions, m/s slip, radians and support vetoes.
No hardware or measured tire limits are tested.
"""
from functools import partial
import unittest

import numpy as np

from steering_isolation import DirectionalProbe, compile_host, geometry, run, trace


class TestSteeringIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()
        cls.dim = geometry()

    def test_isotropic_matches_unmodified_elliptic_probe(self):
        original = trace(self.lib, .0005, 1, 'elliptic')
        matched = trace(self.lib, .0005, 1, 'elliptic',
                        probe=partial(DirectionalProbe, lateral=.7, gain=12))
        for key in ('valid', 'yaw_rad', 'obs_m_s_FL', 'min_load_N', 'drive_yaw_Nm',
                    'lateral_yaw_Nm', 'long_slip_m_s_RR', 'lat_slip_m_s_RR'):
            np.testing.assert_allclose([r[key] for r in original[48:]],
                                       [r[key] for r in matched[48:]], rtol=1e-7, atol=1e-6)

    def test_gain_and_lateral_friction_are_separate_factors(self):
        nominal = run(self.lib, self.dim, .0005, 1, .7, 12)['window']
        gain = run(self.lib, self.dim, .0005, 1, .7, 16)['window']
        scrub = run(self.lib, self.dim, .0005, 1, .07, 12)['window']
        for w in nominal, gain, scrub:
            self.assertAlmostEqual(w['request_delta_m_s'], .2552, places=6)
            self.assertAlmostEqual(w['slew_delta_m_s'], w['request_delta_m_s'])
        self.assertAlmostEqual(nominal['free_delta_m_s'], scrub['free_delta_m_s'])
        self.assertAlmostEqual(nominal['overall_fraction'], .02053, delta=.001)
        self.assertGreater(gain['mean_abs_torque_Nm'], nominal['mean_abs_torque_Nm'])
        self.assertLess(gain['overall_fraction'], .04)
        self.assertGreater(scrub['mean_abs_lat_slip_m_s'], .10)
        self.assertLess(abs(scrub['lateral_yaw_Nm']), 20.)
        self.assertAlmostEqual(scrub['delivered_fraction'], .778, delta=.005)
        self.assertAlmostEqual(scrub['overall_fraction'], .769, delta=.005)

    def test_mirrored_turns_and_straight(self):
        for direction in (1, -1, 0):
            result = run(self.lib, self.dim, .001, direction, .07, 12)
            self.assertIsNone(result['veto_s'])
            self.assertEqual(result['wheel_clips'], 0)
            self.assertAlmostEqual(result['final_heading_deg'], direction * 36.412, delta=.02)
            self.assertAlmostEqual(result['window']['mean_wheel_m_s'], .24, delta=.001)
            if direction == 0:
                self.assertIsNone(result['window']['overall_fraction'])
                self.assertIsNone(result['window']['delivered_fraction'])

    def test_support_veto_excludes_score(self):
        result = run(self.lib, self.dim, .001, 1, .35, 16)
        self.assertEqual(result['reason'], 'support')
        self.assertAlmostEqual(result['veto_s'], .49, delta=.01)
        self.assertIsNone(result['window'])
        self.assertNotIn('final_heading_deg', result)

    def test_invalid_inputs_fail(self):
        for mu, gain in ((0, 12), (np.nan, 12), (.7, -1), (.7, np.inf)):
            with self.assertRaises(ValueError):
                DirectionalProbe(.0005, 'elliptic', lateral=mu, gain=gain)
        with self.assertRaises(ValueError):
            DirectionalProbe(.0005, 'baseline', lateral=.7, gain=12)


if __name__ == '__main__':
    unittest.main()
