"""python -B test_unload_detection.py checks offline SI warning and sensor timing.
Exercises V4 samples and synthetic force traces only. No physical validation.
"""
import unittest

import numpy as np

from unload_detection import compile_host, reference, report, warning


class TestWarnings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = report(compile_host())

    def test_causal_body_warning(self):
        a = [[0., 0., 9.8], [0., 0., 9.8], [.15, .20, 9.8]]
        np.testing.assert_array_equal(warning(a), [False, True])
        np.testing.assert_array_equal(warning(a[:-1]), warning(a)[:-1])
        for bad in ([[0., 0., 0.]], [[0., 0.], [1., 1.]], [[0., 0., 0.], [0., np.nan, 0.]]):
            with self.assertRaises(ValueError):
                warning(bad)

    def test_vetoes_and_force_windows(self):
        cases = self.results['cases']
        self.assertEqual([(c['case'], c['step_ms'], c['fault']) for c in cases if c['fault']],
                         [('turn', 1., dict(tick=92, reason='support')),
                          ('strip', 1., dict(tick=273, reason='support')),
                          ('strip', .5, dict(tick=289, reason='support'))])
        for c in cases:
            for event in c['events']:
                self.assertEqual(event['loss_steps'], 1)
                self.assertTrue(0 < event['gap_um'] < 10)
                self.assertGreater(min(event['previous_N'], event['next_N']), 150.)
                self.assertTrue(all(not r['before_recovery'] for r in event['reference']))

    def test_warning_tradeoff(self):
        r = self.results
        self.assertEqual((r['ticks'], r['loss_ticks']), (2569, 3))
        self.assertEqual(r['warnings']['static'], dict(missed=3, false=0))
        self.assertEqual(r['warnings']['delta_025'], dict(missed=0, false=12))
        self.assertEqual(r['warnings']['delay_5ms']['missed'], 3)
        self.assertGreater(r['warnings']['noise_005']['missed'], 0)

    def test_slow_transfer_is_missed(self):
        for t in self.results['transfer']:
            self.assertEqual(t['loss_ticks'], 51)
            self.assertEqual(t['warned_during_loss'], 0)
            self.assertGreater(t['min_static_N'], 130.)
            self.assertGreaterEqual(t['first_post_warning_ms'], 255.)

    def test_sensor_phase_and_recovery_boundary(self):
        force = [180., 180., 0., 180., 180.]
        raw = reference(force, 1., 200, 0.)
        self.assertEqual((raw['captures'], raw['phases'], raw['before_recovery']), (1, 5, 0))
        self.assertEqual(reference(force, 1., 1000, 1.)['captures'], 0)
        delayed = self.results['synthetic_20ms'][-1]
        self.assertEqual((delayed['earliest_ms'], delayed['latest_ms']), (4., 4.5))
        self.assertEqual(delayed['before_recovery'], delayed['phases'])

    def test_reject_undefined_traces_and_period(self):
        for f in ([0., 0., 10.], [30., 2., 30.], [30., 0., 30., 0., 30.], [30., np.nan, 30.]):
            with self.assertRaises(ValueError):
                reference(f, 1., 200, 1.)
        with self.assertRaises(ValueError):
            reference([180., 0., 180.], 1., 2000, 0.)


if __name__ == '__main__':
    unittest.main()
