"""python -B test_combined_control.py checks V4 height and tilt in simulation.

Unittest output for synthetic load cases (N), hip offsets (rad), and dwell
times (ms). No files, hardware timing or physical acceptance checks.
"""
import unittest
from unittest.mock import patch

import numpy as np

from bridge import Loop, RIDE, compile_host
from combined_control import (DT, HOLD, J, LAWS, MPC_BOUND, NAMES, REF, TOTAL, TRIALS,
                              WIDTH, HeightMPC, LoadedPlant, SingleClip,
                              combined_score, design, pulse, run)


class CombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()
        cls.nominal = {law: run(cls.lib, TRIALS['nominal'], law) for law in LAWS}

    def test_force_is_applied_at_the_requested_hip(self):
        plant = LoadedPlant(TRIALS['nominal'])
        for start, sign, corner in [(HOLD, 1, 'FL'), (3*HOLD, -1, 'RR')]:
            self.assertEqual(pulse(start, swap=True), 'RR' if sign == 1 else 'FL')
            for tick in (start-1, start, start+WIDTH-1, start+WIDTH):
                plant.tick = tick
                plant._forces()
                wrench = plant.d.xfrc_applied[plant.base]
                if start <= tick < start+WIDTH:
                    self.assertEqual(pulse(tick), corner)
                    pivot = plant.d.body(corner+'_upper').xpos
                    arm = pivot - plant.d.xipos[plant.base]
                    np.testing.assert_allclose(wrench[:3], [0., 0., -150.])
                    np.testing.assert_allclose(wrench[3:], np.cross(arm, wrench[:3]))
                else:
                    np.testing.assert_array_equal(wrench, np.zeros(6))

    def test_mpc_translates_the_entire_horizon_before_limiting(self):
        loop = Loop(self.lib)
        mpc, single = HeightMPC(loop), SingleClip(loop)
        np.testing.assert_allclose(mpc.H @ mpc.free, -mpc.F, atol=1e-8, rtol=1e-10)
        A, B, *_ = design(DT)
        for height in (.004, -.004):
            loop.state.height = height
            feedforward = mpc.correct(np.zeros(6))
            np.testing.assert_allclose(feedforward, -height/J)
            target = np.array([loop.state.height, 0., 0., 0., 0., 0.])
            np.testing.assert_allclose(A @ target + B @ feedforward, target, atol=1e-12)
            error = np.array([.002, .003, -.004, -.01, .005, .002])
            np.testing.assert_allclose(mpc.correct(error), single.correct(error), atol=1e-10)
        self.assertEqual(mpc.active, 0)

    def test_loaded_steps_return_to_neutral_and_respect_total_bound(self):
        for law, (s, rows) in self.nominal.items():
            with self.subTest(law=law):
                self.assertIsNone(s['veto'])
                self.assertEqual(len(rows), TOTAL)
                self.assertGreater(s['hip_bound_ticks'], 0)
                self.assertEqual(s['torque_limit_substeps'], 0)
                self.assertEqual(sum(bool(r['force_N']) for r in rows), 2*WIDTH)
                targets = [r[f'hip_{n}_rad'] for r in rows if r['valid'] for n in NAMES]
                self.assertLessEqual(max(abs(np.array(targets)-RIDE)), MPC_BOUND+2e-7)
                for h in s['holds'][1:]:
                    self.assertLess(abs(h['incremental_error_mm']), .15)
                    if h['target_mm']:
                        self.assertLess(h['tilt_recovery_ms'], h['combined_recovery_ms'])
                        self.assertIsNotNone(h['absolute_recovery_ms'])
        self.assertLess(self.nominal['mpc'][0]['max_projected_step_rad'], 1e-8)
        self.assertEqual(self.nominal['lqr'][0]['holds'][1]['combined_recovery_ms'], 565)

    def test_weak_springs_leave_absolute_height_error(self):
        stats, _ = run(self.lib, TRIALS['weak'], 'lqr')
        up = stats['holds'][1]
        self.assertLess(up['height_mm'], REF['qpos'][2]*1000)
        self.assertAlmostEqual(up['change_mm'], 4., delta=.2)
        self.assertIsNotNone(up['combined_recovery_ms'])
        self.assertIsNone(up['absolute_recovery_ms'])

    def test_derating_can_limit_torque_without_a_veto(self):
        stats, _ = run(self.lib, TRIALS['derated'], 'mpc')
        self.assertIsNone(stats['veto'])
        self.assertGreater(stats['torque_limit_substeps'], 0)
        self.assertLessEqual(stats['peak_hip_Nm'], .5*REF['hip_stall_Nm'])

    def test_support_veto_stops_trace_and_cancels_scoring(self):
        for law in ('lqr', 'mpc'):
            s, rows = run(self.lib, TRIALS['overload'], law)
            self.assertEqual(s['veto']['reason'], 'support')
            self.assertEqual(rows[-1]['tick'], s['veto']['tick'])
            self.assertLessEqual(rows[-1]['min_wheel_N'], 1.)
            self.assertFalse(rows[-1]['valid'])
            self.assertEqual(s['holds'], [])
            with self.assertRaises(ValueError):
                combined_score(rows)

    def test_invalid_solver_output_never_becomes_a_fallback(self):
        with patch.object(HeightMPC, 'correct', return_value=np.full(4, np.nan)):
            stats, rows = run(self.lib, TRIALS['nominal'], 'mpc')
        self.assertEqual(stats['veto'], {'tick': 48, 'reason': 'solver'})
        self.assertIsNone(rows[-1]['hip_FL_rad'])
        self.assertFalse(stats['holds'])


if __name__ == '__main__':
    unittest.main()
