"""Run python -B -m unittest -v test_drive_probe for V4 D1 regressions.

Exercise the host C loop, SI wheel commands and MuJoCo contact probes at
two integration steps. These checks cover an offline fixture only.
"""
import unittest

import numpy as np

from drive_probe import NAMES, RADIUS, compile_host, summary, trace
from exercise import exercise


class TestDriveProbe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()
        cls.left = trace(cls.lib, .0005, 1)

    def test_matches_original_turn(self):
        base = exercise(self.lib, 'turn', step=.0005)
        measured = summary(self.left)
        self.assertIsNone(measured['veto_s'])
        self.assertAlmostEqual(measured['active_request_deg'], base['requested_yaw_deg'])
        self.assertAlmostEqual(measured['heading_deg'], base['turn_deg'])
        self.assertAlmostEqual(measured['heading_deg'], 1.516, delta=.03)
        for row in self.left:
            for name in NAMES:
                limit = row['limit_Nm_' + name]
                raw = row['raw_Nm_' + name]
                self.assertAlmostEqual(max(-limit, min(limit, raw)), row['applied_Nm_' + name])

    def test_loaded_straight(self):
        straight = summary(trace(self.lib, .001, 0))
        self.assertIsNone(straight['veto_s'])
        self.assertAlmostEqual(straight['heading_deg'], 0., delta=1e-4)
        self.assertAlmostEqual(straight['window']['mean_wheel_m_s'], .24, delta=.002)

    def test_mirrored_contact_moments_and_rotor(self):
        for sign, rows in ((1, self.left), (-1, trace(self.lib, .0005, -1))):
            stats = summary(rows)
            self.assertIsNone(stats['veto_s'])
            w = stats['window']
            self.assertAlmostEqual(sign * w['request_delta_m_s'], .2552, places=6)
            self.assertAlmostEqual(w['slew_delta_m_s'], w['request_delta_m_s'])
            # Independent steady-state check for the unloaded reference.
            self.assertAlmostEqual(w['free_delta_m_s'], w['request_delta_m_s'] * 12 / 12.04)
            self.assertAlmostEqual(sign * w['loaded_delta_m_s'], .01721, delta=.0005)
            self.assertGreater(sign * w['drive_yaw_Nm'], 70.)
            self.assertLess(abs(w['drive_yaw_Nm'] + w['lateral_yaw_Nm']), .2)
            self.assertGreater(w['mean_abs_lat_slip_m_s'], .001)
            self.assertAlmostEqual(sign * stats['heading_deg'], 1.516, delta=.03)
            # The speed error sustains opposite torques on the two sides.
            expected = (w['request_delta_m_s'] - w['loaded_delta_m_s']) * 12 / (2 * RADIUS)
            self.assertAlmostEqual(w['mean_abs_torque_Nm'], abs(expected), delta=.01)

    def test_support_veto_excludes_window(self):
        for direction in (1, -1):
            rows = trace(self.lib, .001, direction)
            stats = summary(rows)
            self.assertEqual(stats['reason'], 'support')
            self.assertAlmostEqual(stats['veto_s'], .46)
            self.assertIsNone(stats['window'])
            self.assertFalse(any(row['valid'] for row in rows if row['time_s'] >= stats['veto_s']))

    def test_double_torque_limit(self):
        other = trace(self.lib, .0005, 1, 'double_limit')
        self.assertEqual(summary(self.left)['wheel_clips'], 0)
        self.assertEqual(summary(other)['wheel_clips'], 0)
        self.assertAlmostEqual(other[250]['limit_Nm_FL'], 2 * self.left[250]['limit_Nm_FL'])
        for field in ['yaw_rad'] + ['obs_m_s_' + n for n in NAMES]:
            np.testing.assert_allclose([row[field] for row in self.left],
                                       [row[field] for row in other], atol=1e-10, rtol=0)

    def test_elliptic_cone_step_sensitivity(self):
        headings = []
        for step in (.001, .0005):
            stats = summary(trace(self.lib, step, 1, 'elliptic'))
            self.assertIsNone(stats['veto_s'])
            self.assertLess(stats['window']['loaded_delta_m_s'], .02)
            headings.append(stats['heading_deg'])
        self.assertAlmostEqual(*headings, delta=.01)


if __name__ == '__main__':
    unittest.main()
