"""python -B test_compare_controls.py checks the offline C1 comparison.

Exercises simulated SI sensor frames, command bounds, pulse recovery (ms)
and synthetic timing boundaries. Reports unittest results, no hardware timing.
"""
import math
import unittest
from unittest.mock import patch

import numpy as np

from bridge import Decision, compile_host
from compare_controls import (DT, MPC_BOUND, RIDE, STEPS, MatchedMPC, Plant,
                              Trial, design, recovery_ms, replay, run, timing)


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_matched_cost(self):
        solver = MatchedMPC()
        A, B, Q, R, P, K = design(DT)
        self.assertAlmostEqual(STEPS * DT, .2)
        np.testing.assert_allclose(solver.free[:4], -K, atol=1e-9, rtol=0.)
        # Independently roll out the cost difference relative to zero input.
        x = np.array([.003, .04, -.01, .03, .1, -.2])
        u = np.linspace(-MPC_BOUND, MPC_BOUND, STEPS * 4)
        controlled = passive = x
        difference = 0.
        for i, action in enumerate(u.reshape(-1, 4)):
            controlled = A @ controlled + B @ action
            passive = A @ passive
            W = P if i == STEPS - 1 else Q
            difference += (controlled @ W @ controlled - passive @ W @ passive
                           + action @ R @ action)
        self.assertAlmostEqual(u @ solver.H @ u + 2 * u @ solver.F @ x, difference, places=8)

    def test_nominal_closed_loop_and_replay(self):
        lqr, frames, left = run(self.lib, Trial(), capture=True)
        same = replay(self.lib, frames)
        mpc, other, right = run(self.lib, Trial(), MatchedMPC(), capture=True)
        self.assertEqual((same['frames'], same['compared'], same['solver_failures']), (600, 552, 0))
        self.assertAlmostEqual(same['max_hip_difference_deg'], .5134, places=3)
        self.assertEqual(same['mpc_bound_ticks'], 45)
        self.assertLess(mpc['max_projected_step_rad'], 1e-8)
        # Sensor input agrees at reset, and diverges as each policy drives its own plant.
        self.assertEqual(bytes(frames[0][0]), bytes(other[0][0]))
        self.assertNotEqual(bytes(frames[130][0]), bytes(other[130][0]))
        for stats, rows, peak in [(lqr, left, 3.22818), (mpc, right, 3.22546)]:
            self.assertIsNone(stats['fault'])
            self.assertEqual(stats['solver_failures'], 0)
            self.assertEqual(stats['host']['calls'], 552)
            self.assertAlmostEqual(stats['peak_tilt_deg'], peak, delta=.0002)
            self.assertEqual(stats['recovery_ms'], 395)
            self.assertEqual(stats['hip_bound_ticks'], 45)
            self.assertEqual(stats['torque_limit_substeps'], 0)
            hips = np.array([row[-4:] for row in rows if row[3]], dtype=float)
            self.assertLessEqual(abs(hips - RIDE).max(), MPC_BOUND + 2e-7)
        # Changing an input in the recorded sequence must fail the byte check.
        self.assertTrue(Decision.from_buffer_copy(frames[100][2]).valid)
        frames[100][0].supported = 0
        with self.assertRaisesRegex(RuntimeError, 'C decision changed'):
            replay(self.lib, frames)

    def test_unconstrained_agreement(self):
        _, frames, _ = run(self.lib, Trial((30., 20.)), capture=True)
        same = replay(self.lib, frames)
        self.assertEqual(same['compared'], 552)
        self.assertEqual(same['mpc_bound_ticks'], 0)
        self.assertLess(same['max_hip_difference_deg'], math.degrees(3e-7))

    def test_solver_failure_cannot_become_lqr_fallback(self):
        solver = MatchedMPC()
        for failure in (ArithmeticError('no convergence'), np.full(4, np.nan),
                        np.full(4, MPC_BOUND + 1e-8)):
            with self.subTest(failure=failure), patch.object(solver, 'correct', side_effect=[failure]):
                stats, _, trace = run(self.lib, Trial(), solver)
                self.assertEqual(stats['fault'], dict(tick=48, reason='solver'))
                self.assertEqual(stats['solver_failures'], 1)
                self.assertIsNone(stats['peak_tilt_deg'])
                self.assertIsNone(stats['recovery_ms'])
                self.assertEqual(trace[-1][-4:], [None] * 4)

    def test_veto_is_not_solver_failure(self):
        solver = MatchedMPC()
        with patch.object(Plant, 'contacts', return_value=(np.zeros(4), False)):
            stats, _, _ = run(self.lib, Trial(), solver)
        self.assertEqual(stats['fault'], dict(tick=48, reason='support'))
        self.assertIsNone(stats['host'])
        self.assertIsNone(stats['recovery_ms'])
        self.assertEqual(stats['solver_failures'], 0)

    def test_settling_includes_rebound_and_full_dwell(self):
        self.assertEqual(recovery_ms([.5] * 41), 0)
        trace = [.8] + [.1] * 45 + [.51] + [.5] * 41
        self.assertEqual(recovery_ms(trace), 235)
        self.assertIsNone(recovery_ms(trace[:-1]))
        self.assertIsNone(recovery_ms(trace + [.51]))

    def test_host_deadline_boundaries(self):
        times = timing([2_000_000, 2_000_001, 4_999_999, 5_000_000, 5_000_001])
        self.assertEqual(times['imu_age_over_2ms'], 4)
        self.assertEqual(times['missed_release'], 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
