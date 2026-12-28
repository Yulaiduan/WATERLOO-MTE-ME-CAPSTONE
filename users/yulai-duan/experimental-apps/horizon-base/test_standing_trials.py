"""Run python -B test_standing_trials.py to check the offline V4 trials.

Synthetic hip angles (rad), speeds (rad/s), torques (N m), delays (ms) and
height holds (mm). Outputs unittest results only. No real drive or timing test.
"""
from types import SimpleNamespace
import unittest

import numpy as np

from bridge import Loop, RIDE, compile_host
from combined_control import DT, J, MPC_BOUND, NEUTRAL, Trial, design, run
from standing_trials import (PROFILES, STEPS, EnvelopeMPC, Profile,
                             StandingPlant, evaluate)


class StandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_target_delay_precedes_servo_and_preserves_slew(self):
        for dt in (.001, .0005):
            plant = StandingPlant(Trial(physics_s=dt), profile=Profile())
            request = NEUTRAL.copy()
            request[:4] += .05
            # With no integration, only the queued target can change PD torque.
            for _ in range(round(.002/dt)):
                plant.target += np.clip(request-plant.target, -plant.slew, plant.slew)
                plant._forces()
                np.testing.assert_allclose(plant.applied[:4], 0.)
            plant._forces()
            np.testing.assert_allclose(plant.applied[:4], plant.slew[:4]*plant.p['hip_kp_Nm_rad'])
            plant.reset()
            plant._forces()
            np.testing.assert_allclose(plant.applied[:4], 0.)
        with self.assertRaises(ValueError):
            StandingPlant(Trial(), profile=Profile(delay_ms=.5))

    def test_zero_delay_reproduces_reference_trace(self):
        expected, reference = run(self.lib, Trial(), 'lqr')
        stats, rows = evaluate(self.lib, PROFILES['baseline'], .001, 'lqr')
        self.assertEqual(rows, reference)
        self.assertEqual(stats['holds'][1], expected['holds'][1])

    def test_velocity_reduces_allowable_torque_throughout_the_plan(self):
        loop = Loop(self.lib)
        mpc = EnvelopeMPC(loop, torque_scale=.5)
        a, b, *_ = design(DT)
        for sign in (1., -1.):
            loop.state.height = sign*.004
            c = -loop.state.height/J
            q = sign*np.array([.04, .024, .019, .02])
            dq = sign*np.array([.8, .5, .3, .1])
            mpc.frame = SimpleNamespace(q=RIDE+q, dq=dq)
            x = np.array([-J*q.mean()-loop.state.height, -.01*sign, .02*sign,
                          -J*dq.mean(), .06*sign, -.08*sign])
            mpc.correct(x)
            self.assertLessEqual(abs(mpc.plan).max(), MPC_BOUND)
            # Cross-check each state by forward propagation, independently
            # of the lifted torque inequalities and the optimizer's residual.
            limits = []
            for k, move in enumerate(mpc.plan.reshape(STEPS, 4)):
                if k:
                    q, dq = mpc.mapping @ x[:3] + c, mpc.mapping @ x[3:]
                torque = mpc.kp*(move-q) - mpc.kd*dq
                fraction = abs(torque)/mpc.stall + abs(dq)/mpc.speed_limit
                self.assertLessEqual(fraction.max(), 1.+1e-8)
                limits.append(fraction.max())
                x = a @ x + b @ (move-c)
            self.assertAlmostEqual(limits[0], 1.)
            self.assertAlmostEqual(max(limits[1:]), 1.)
        self.assertEqual(mpc.motor_ticks, 2)

    def test_invalid_envelope_and_overspeed_fail_without_a_plan(self):
        loop = Loop(self.lib)
        with self.assertRaises(ValueError):
            EnvelopeMPC(loop, torque_scale=0.)
        mpc = EnvelopeMPC(loop, torque_scale=1.)
        mpc.frame = SimpleNamespace(q=NEUTRAL[:4], dq=np.full(4, mpc.speed_limit+1.))
        with self.assertRaises(ArithmeticError):
            mpc.correct(np.zeros(6))
        self.assertIsNone(mpc.plan)

    def test_absolute_height_includes_preload_bias(self):
        for name, direction in [('less_assist', -1), ('more_assist', 1)]:
            stats, _ = evaluate(self.lib, PROFILES[name], .001, 'lqr')
            self.assertIsNone(stats['veto'])
            self.assertGreater(direction*stats['holds'][0]['z_from_reset_mm'], 4.)
            for hold in stats['holds']:
                self.assertAlmostEqual(hold['change_mm'], hold['target_mm'], delta=.12)
                self.assertIsNone(hold['absolute_recovery_ms'])
                if hold['target_mm']:
                    self.assertIsNotNone(hold['combined_recovery_ms'])

    def test_both_laws_return_to_stance_despite_derating(self):
        for dt in (.001, .0005):
            base, candidate = [evaluate(self.lib, PROFILES['derated'], dt, law)[0]
                               for law in ('lqr', 'envelope')]
            for stats in (base, candidate):
                self.assertIsNone(stats['veto'])
                self.assertEqual(len(stats['holds']), 5)
                for hold in stats['holds']:
                    self.assertIsNotNone(hold['absolute_recovery_ms'])
                self.assertEqual(stats['host']['calls'], stats['active_ticks'])
            self.assertGreater(candidate['motor_constraint_ticks'], 0)
            self.assertGreater(candidate['torque_limit_ms'], 0.)
            self.assertLess(candidate['torque_limit_ms'], base['torque_limit_ms'])

    def test_interruptions_discard_the_entire_profile(self):
        for law in ('lqr', 'envelope'):
            for name in ('feedback_loss', 'overload'):
                stats, rows = evaluate(self.lib, PROFILES[name], .001, law)
                self.assertFalse(stats['holds'])
                self.assertFalse(rows[-1]['valid'])
                self.assertIsNone(rows[-1]['hip_FL_rad'])
                if name == 'feedback_loss':
                    self.assertEqual(stats['veto'], dict(tick=PROFILES[name].loss_tick, reason='imu'))
                else:
                    self.assertIn(stats['veto']['reason'], ('support', 'solver'))
                    if stats['veto']['reason'] == 'solver':
                        self.assertTrue(stats['solver_failure'])


if __name__ == '__main__':
    unittest.main()
