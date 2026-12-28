"""Run python -B -m unittest test_steering_uncertainty.

Exercise V4 MAE envelopes (N, N m) with offsets, quantization, and invalid
synthetic traces. No instrument behavior or transient clock tolerance is measured.
"""
import math
import unittest

from steering_bench import analyze, example
from steering_uncertainty import CHECK, CONTACT, DRIVE, interval, limit, prepare, skew


class Uncertainty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = example()
        cls.samples = prepare(cls.rows)

    def test_zero_errors_recover_nominal_fit_and_holdouts(self):
        nominal = analyze(self.rows)
        for axle, samples in self.samples.items():
            for kind, metric, slope, factor in [
                    (CONTACT, 'force_mae_N', 'lateral_N_s_m', .001),
                    (DRIVE, 'torque_mae_Nm', 'drive_Nm_s_rad', 1)]:
                case = interval(samples, kind, 0., 0.)
                self.assertTrue(case['separated'])
                for bound in case['slope']:
                    self.assertAlmostEqual(bound, factor*nominal[axle][slope])
                for name in CHECK:
                    for bound in case['mae'][name]:
                        self.assertAlmostEqual(bound, nominal[axle]['runs'][name][metric])

    def test_quantization_and_constant_offset_in_both_fit_and_check(self):
        # Quantization contributes at most half a step plus a fixed offset.
        # Reverse the sign across tires so no common-mode cancellation is needed.
        for polarity in (-1, 1):
            rows = [list(row) for row in self.rows]
            for row in rows:
                sign = polarity if row[5].endswith('R') else -polarity
                for key, step in [(7, 1.), (8, .0001), (10, .01), (12, .1)]:
                    row[key] = (round(row[key]/step)+sign*.5)*step
                row[9] += sign*.0005
            noisy = analyze(rows)
            for axle, s in self.samples.items():
                for case, metric in [(interval(s, CONTACT, .1, 1), 'force_mae_N'),
                                     (interval(s, DRIVE, .01, .1, .5), 'torque_mae_Nm')]:
                    self.assertTrue(case['separated'])
                    for run in CHECK:
                        lo, hi = case['mae'][run]
                        self.assertLessEqual(lo, noisy[axle]['runs'][run][metric])
                        self.assertGreaterEqual(hi, noisy[axle]['runs'][run][metric])

    def test_limit_brackets_and_opposite_channel_control(self):
        for kind, error, dr, expected in [(CONTACT, 1, 0, .170575), (DRIVE, .1, .5, .013212)]:
            result = limit(self.samples, kind, error, dr)
            lo, hi = result['separated'], result['unresolved']
            self.assertAlmostEqual(lo, expected, places=5)
            self.assertLess(hi-lo, 1e-7)
            self.assertTrue(all(interval(s, kind, lo, error, dr)['separated'] for s in self.samples.values()))
            self.assertFalse(all(interval(s, kind, hi, error, dr)['separated'] for s in self.samples.values()))
            self.assertLess(hi, limit(self.samples, kind, 0)['separated'])

    def test_ambiguous_and_invalid_inputs(self):
        s = self.samples['rear']
        self.assertFalse(interval(s, CONTACT, .2, 1)['separated'])
        self.assertFalse(interval(s, DRIVE, .02, .1, .5)['separated'])
        self.assertIsNone(limit(self.samples, DRIVE, 100))
        self.assertIn('reason', interval(s, CONTACT, 20, 0))
        for params in [(DRIVE, -1, 0), (CONTACT, math.nan, 0), (DRIVE, 0, math.inf),
                       (DRIVE, 0, 0, 150), ('unknown', 0, 0)]:
            with self.assertRaises(ValueError):
                interval(s, *params)

    def test_missing_frame_and_inconsistent_commands(self):
        for rows in (self.rows[:-4], self.rows[1:], self.rows[:-800]):
            with self.assertRaises(ValueError):
                prepare(rows)
        rows = [list(r) for r in self.rows]
        for r in rows:
            if r[2] == DRIVE:
                r[11] += .001
        with self.assertRaisesRegex(ValueError, 'Mismatched'):
            prepare(rows)

    def test_steady_window_shift_keeps_holdouts_independent(self):
        change = skew(self.rows)
        self.assertTrue(0 < change['force_mae_N'] < .001)
        self.assertTrue(0 < change['torque_mae_Nm'] < .001)
