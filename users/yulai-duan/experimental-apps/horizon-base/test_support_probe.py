"""python -B test_support_probe.py checks simulated E1 diagnostics in mm and N.
Exercises the V4 fixture and timing conventions only. No hardware interfaces.
"""
import unittest

from bridge import compile_host
from support_probe import STEPS, lift_sweep, replay, score


class ProbeTests(unittest.TestCase):
    def test_causal_scoring(self):
        spreads = [0., 2., 3., 0.]
        supported = [True, True, False, True]
        now, lag = [score(spreads, supported, 1, d, 2.) for d in (0, 1)]
        self.assertEqual((now['false_stops'], now['missed_losses']), (0, 0))
        self.assertEqual((lag['false_stops'], lag['missed_losses']), (1, 1))
        self.assertEqual((lag['ticks'], lag['loss_ticks'], lag['delay_ms']), (3, 1, 5.))

    def test_invalid_windows(self):
        for data, start, delay in [([0.], 0, 1), ([0.], 1, 0), ([float('nan')], 0, 0)]:
            with self.assertRaises(ValueError):
                score(data, [True], start, delay, 2.)

    def test_lift_and_common_translation(self):
        for step in STEPS:
            stand, small, larger, high, airborne = lift_sweep(step)
            self.assertGreater(min(stand['normal_N']), 1.)
            for row in [small, larger, high]:
                self.assertEqual(row['normal_N'][0], 0.)
                self.assertGreater(min(row['normal_N'][1:]), 1.)
            self.assertLess(small['spread_mm'], 2.)
            self.assertGreater(larger['spread_mm'], 2.)
            self.assertAlmostEqual(high['spread_mm'], 45.86, delta=.02)
            self.assertEqual(max(airborne['normal_N']), 0.)
            self.assertEqual(airborne['spread_mm'], stand['spread_mm'])

    def test_support_veto_and_diagnostic_disagreement(self):
        lib = compile_host()
        for case, step, tick in [('turn', .001, 92), ('turn', .0005, None),
                                 ('strip', .001, 273), ('strip', .0005, 289)]:
            with self.subTest(case=case, step=step):
                result = replay(lib, case, step)
                self.assertEqual(result['fault'], None if tick is None else
                                 dict(reason='support', tick=tick))
                for entry in result['scores']:
                    self.assertEqual(entry['ticks'], (tick+1 if tick else 600)-48)
                    self.assertEqual(entry['loss_ticks'], int(tick is not None))
                    if case == 'strip':
                        self.assertGreater(entry['false_stops'], 0)
                    elif tick is not None and entry['threshold_mm'] == 2.:
                        self.assertEqual(entry['missed_losses'], 1)


if __name__ == '__main__':
    unittest.main()
