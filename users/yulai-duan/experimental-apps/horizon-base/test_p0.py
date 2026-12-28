"""python -B test_p0.py tests the offline operator, telemetry, IMU and C scheduler.
SI signals use a common simulated 5 ms clock. The C decision only drives MuJoCo.
"""
import unittest

from bridge import Loop, compile_host
from exercise import exercise
from mock_drives import roundtrip_status
from p0_replay import SimulatedStack


class FullPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_match_original_trace(self):
        # Compare decisions before they affect the plant, including vetoed ticks.
        for case, dt in [('drive', .001), ('reverse', .001), ('pulse', .001),
                         ('turn', .001), ('turn', .0005), ('turn_right', .001),
                         ('turn_right', .0005), ('strip', .001), ('strip', .0005)]:
            with self.subTest(case=case, dt=dt):
                direct = Loop(self.lib)
                stack = SimulatedStack()
                trial = self

                class Compare:
                    state = stack.state

                    def step(self, frame, goal):
                        expected = direct.step(frame, goal)
                        actual = stack.step(frame, goal)
                        trial.assertEqual(bytes(expected), bytes(actual), (case, dt, frame.now))
                        trial.assertEqual(bytes(direct.state), bytes(stack.state))
                        return actual

                result = exercise(self.lib, case, step=dt, loop=Compare(),
                                  status_adapter=roundtrip_status)
                self.assertGreater(result['active'], 0)
                if case in ('turn', 'turn_right') and dt == .0005:
                    sign = 1 if case == 'turn' else -1
                    self.assertIsNone(result['fault'])
                    self.assertAlmostEqual(sign*result['requested_yaw_deg'], 47.67, places=2)
                    self.assertGreater(sign*result['turn_deg'], 0.)

    def test_faults_and_no_resumption(self):
        cases = [('link_loss', None, 'lease'), ('imu_loss', None, 'imu'),
                 ('encoder_loss', None, 'encoder'), ('stick_loss', None, 'release'),
                 ('release', None, 'release'), ('stop', None, 'stop'),
                 ('drive', 'missing', 'encoder'), ('drive', 'stale', 'encoder'),
                 ('drive', 'fault', 'drive_fault'), ('drive', 'old_imu', 'imu'),
                 ('drive', 'support_unknown', 'support')]
        for case, injected, reason in cases:
            with self.subTest(case=case, injected=injected):
                result = exercise(self.lib, case, loop=SimulatedStack(injected),
                                  status_adapter=roundtrip_status)
                tick = 208 if reason == 'release' else 220
                self.assertEqual(result['fault'], dict(tick=tick, reason=reason))
                self.assertEqual(result['requests_after_veto'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
