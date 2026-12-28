"""python -B test_system_replay.py. Combined offline 5 ms loop checks.
Compare simulated heading in degrees and check veto timing. No physical I/O.
"""
import unittest
from system_replay import run


class CombinedTests(unittest.TestCase):
    def test_original_interruptions(self):
        for case, reason in [('link_loss','lease'), ('stick_loss','release'), ('stop','stop'),
                             ('release','release'), ('encoder_loss','encoder'), ('imu_loss','imu')]:
            with self.subTest(case=case):
                row = run(case)
                self.assertEqual(row['fault'], dict(tick=208 if reason == 'release' else 220,
                                                     reason=reason))
                self.assertEqual(row['requests_after_veto'], 0)

    def test_cross_component_interruptions(self):
        for fault, reason in [('lost_poll','encoder'), ('missed_report','imu'),
                              ('old_at_finish','imu'), ('overrun','cycle'),
                              ('drive_fault','drive_fault'), ('unknown_support','support')]:
            with self.subTest(fault=fault):
                row = run('drive', mode='pi', disturbance=fault)
                self.assertEqual(row['fault'], dict(tick=220, reason=reason))
                self.assertEqual(row['requests_after_veto'], 0)

    def test_motion(self):
        for name, sign in [('drive',1), ('reverse',-1)]:
            row = run(name)
            self.assertIsNone(row['fault'])
            self.assertGreater(sign*row['forward_m'], .4)
        for mode in ('baseline','pi'):
            for name, sign in [('turn',1), ('turn_right',-1)]:
                row = run(name, .0005, mode)
                self.assertIsNone(row['fault'])
                self.assertAlmostEqual(sign*row['requested_yaw_deg'], 47.67, places=2)
                self.assertAlmostEqual(sign*row['turn_deg'], 1.516 if mode == 'baseline' else 1.951,
                                       delta=.03)
        for name in ('turn','turn_right'):
            row = run(name)
            self.assertEqual(row['fault'], dict(tick=92, reason='support'))
            self.assertEqual(row['requests_after_veto'], 0)


if __name__ == '__main__':
    unittest.main()
