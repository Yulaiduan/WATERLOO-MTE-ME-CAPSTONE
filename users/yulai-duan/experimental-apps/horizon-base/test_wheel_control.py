"""Run python -B -m unittest -v test_wheel_control for offline D2 checks.

Verify speed-loop bounds (m/s), torque-law equivalence (N m), simulated
tracking and support vetoes. All inputs are synthetic and hardware is absent.
"""
import unittest

import numpy as np

from drive_probe import summary, trace
from wheel_control import (DT, NAMES, NEUTRAL, STOP, Case, Plant, TorquePIPlant,
                           V_MAX, WheelControl, compile_host, run_case)


class TestWheelControl(unittest.TestCase):
    def test_anti_windup_and_neutral(self):
        c = WheelControl()
        for _ in range(200):
            out = c.update([.55, .30, -.55, -.30], [-.5, -.5, .5, .5], valid=True)
            self.assertLessEqual(max(abs(out)), V_MAX)
            self.assertLessEqual(max(abs(c.integral)), c.cap)
        np.testing.assert_allclose(c.integral, [0., .01, 0., -.01], atol=1e-12)
        np.testing.assert_allclose(out, [.55, .31, -.55, -.31])
        c.update([.55, .30, -.55, -.30], [.55, .45, -.55, -.45], valid=True)
        self.assertLess(abs(c.integral[1]), .01)
        np.testing.assert_equal(c.update(np.zeros(4), np.ones(4), valid=True), np.zeros(4))
        np.testing.assert_equal(c.integral, np.zeros(4))

    def test_veto_reset_and_invalid_data(self):
        c = WheelControl()
        c.update([.2] * 4, [-.2] * 4, valid=True)
        self.assertGreater(max(c.integral), 0.)
        np.testing.assert_equal(c.update(None, None, valid=False), np.zeros(4))
        np.testing.assert_equal(c.integral, np.zeros(4))
        np.testing.assert_equal(c.ref, np.zeros(4))
        for speed in ([.2] * 3, [float('nan')] * 4, [8.01] * 4):
            with self.assertRaises(ValueError):
                c.update([.2] * 4, speed, valid=True)

    def test_zero_inner_integral_reproduces_original_dynamics(self):
        for step, lag in ((.001, 0.), (.0005, 10.)):
            opts = dict(physics_dt=step, calibration={'actuator_lag_ms': lag})
            original = Plant(Case(1.), **opts)
            alternate = TorquePIPlant(Case(1.), **opts)
            alternate.ki_torque = 0.
            for i in range(100):
                cmd = NEUTRAL.copy()
                if 20 <= i < 80:
                    cmd[4:] = [.11, .37] * 2
                original.step(cmd)
                alternate.step(cmd)
                np.testing.assert_array_equal(alternate.d.qpos, original.d.qpos)
                np.testing.assert_array_equal(alternate.applied, original.applied)
                np.testing.assert_array_equal(alternate.target, original.target)

    def test_torque_integral_and_reset(self):
        s = TorquePIPlant(Case(1.), physics_dt=.0005)
        cmd = NEUTRAL.copy()
        cmd[4:] = [.11, .37] * 2
        s.step(NEUTRAL)
        for _ in range(65):
            s.step(cmd)
            self.assertLessEqual(max(abs(s.integral_Nm)), s.cap_Nm)
            self.assertLessEqual(max(abs(s.target[4:])), V_MAX)
        self.assertGreater(max(abs(s.integral_Nm)), 0.)
        s.step(NEUTRAL)
        np.testing.assert_equal(s.integral_Nm, np.zeros(4))


class TestComparisons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_matches_d1_and_rejects_interrupted_turns(self):
        for step in (.001, .0005):
            report, _ = run_case(self.lib, step, 1, 'baseline')
            previous = summary(trace(self.lib, step, 1))
            self.assertEqual(report['veto_s'], previous['veto_s'])
            self.assertAlmostEqual(report['final_deg'], previous['heading_deg'])
        report, rows = run_case(self.lib, .0005, -1, 'pi', profile='lower_friction')
        self.assertEqual(report['reason'], 'support')
        self.assertEqual(report['failures'], ['veto'])
        self.assertIsNone(report['tracking'])
        self.assertIsNone(report['stop'])
        for row in rows[round(report['veto_s'] / DT):]:
            self.assertFalse(row['valid'])
            for wheel in NAMES:
                self.assertEqual(row['command_m_s_' + wheel], 0.)
                self.assertEqual(row['integral_m_s_' + wheel], 0.)

    def test_nominal_mirrored_pi_still_misses_target(self):
        for sign in (-1, 1):
            report, rows = run_case(self.lib, .0005, sign, 'pi')
            self.assertIsNone(report['veto_s'])
            self.assertAlmostEqual(sign * report['final_deg'], 1.95, delta=.05)
            self.assertIn('heading', report['failures'])
            self.assertIn('wheel_tracking', report['failures'])
            self.assertGreater(report['tracking']['mean_abs_lat_slip_m_s'], .005)
            self.assertLess(report['stop']['peak_residual_m_s'], .02)
            self.assertEqual(report['bound_hits'], 0)
            for wheel in NAMES:
                self.assertEqual(rows[STOP]['integral_m_s_' + wheel], 0.)
                self.assertEqual(rows[STOP]['command_m_s_' + wheel], 0.)

    def test_straight_and_stop(self):
        for mode in ('pi', 'torque_pi'):
            report, _ = run_case(self.lib, .001, 0, mode)
            self.assertEqual(report['failures'], [])
            self.assertAlmostEqual(report['tracking']['mean_wheel_m_s'], .24, delta=.005)
            self.assertLess(report['stop']['peak_residual_m_s'], .02)


if __name__ == '__main__':
    unittest.main()
