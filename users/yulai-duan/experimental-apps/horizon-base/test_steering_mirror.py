"""Run python -B -m unittest test_steering_mirror for synthetic F03 pairs.

Verify signed slopes (N m s/rad), slip checks (rad/s), loads (N) and CSV
rejections using simulated inertials. No private CAD or bench data required.
"""
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from drive_probe import compile_host
from steering_mirror import HEADER, analyze, example_rows, main
from test_f03_trials import data


BOUNDS = (.02, .10, .0001, 1.)


class Mirror(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lib = compile_host()
        cls.pairs = {}
        for name, weak, lateral, bias in [('clean', False, .70, 0), ('bias', False, .70, 1),
                                          ('weak', True, .70, 1), ('scrub', False, .85, 1)]:
            rows = list(example_rows(data('belt'), lib, weak, lateral, bias))
            cls.pairs[name] = analyze(rows, *BOUNDS)
            if name == 'clean':
                cls.rows = rows

    def edit(self, key, value, index=0):
        rows = list(self.rows)
        row = list(rows[index])
        row[HEADER.index(key)] = value
        rows[index] = row
        return rows

    def test_fixed_bias_is_visible_and_cancels(self):
        clean, bias = self.pairs['clean'], self.pairs['bias']
        self.assertTrue(clean['individual_slip_consistent'])
        self.assertFalse(bias['individual_slip_consistent'])
        self.assertTrue(bias['paired_consistent'])
        for key in ('slope_Nm_s_rad', 'odd_moment_Nm', 'odd_yaw_rad_s', 'odd_slip_residual_rad_s'):
            np.testing.assert_allclose(clean[key], bias[key], atol=1e-10)
        self.assertAlmostEqual(bias['even_yaw_rad_s'], .002, places=7)
        self.assertAlmostEqual(bias['apparent_intercept_Nm'][0], .10 + .02*12/9)

    def test_near_equal_yaw_different_mechanisms(self):
        weak, scrub = self.pairs['weak'], self.pairs['scrub']
        self.assertLess(abs(weak['odd_yaw_rad_s']/scrub['odd_yaw_rad_s'] - 1), .1)
        self.assertLess(max(b[1] for b in weak['slope_bounds_Nm_s_rad']),
                        min(b[0] for b in scrub['slope_bounds_Nm_s_rad']))
        self.assertLess(scrub['response_rad_s_per_Nm']['lateral'],
                        weak['response_rad_s_per_Nm']['lateral'])
        for r, gain in [(weak, 8/9), (scrub, 12/9)]:
            np.testing.assert_allclose(r['slope_Nm_s_rad'], gain)
            for lo, hi in r['slope_bounds_Nm_s_rad']:
                self.assertLess(lo, gain)
                self.assertGreater(hi, gain)

    def test_heading_can_cross_pi(self):
        rows = [list(row) for row in self.rows]
        for row in rows:
            row[7] = (row[7] - .009) % (2*np.pi) - np.pi
        self.assertAlmostEqual(analyze(rows, *BOUNDS)['odd_yaw_rad_s'],
                               self.pairs['clean']['odd_yaw_rad_s'])

    def test_unequal_loaded_radii(self):
        rows = [list(row) for row in self.rows]
        for row in rows:
            for key in ('radius_m_FL', 'shaft_Nm_FL'):
                row[HEADER.index(key)] *= 1.02
            for key in ('target_rad_s_FL', 'shaft_rad_s_FL'):
                row[HEADER.index(key)] /= 1.02
        pair = analyze(rows, *BOUNDS)
        self.assertTrue(pair['paired_consistent'])
        self.assertAlmostEqual(pair['odd_moment_Nm'], self.pairs['clean']['odd_moment_Nm'])
        self.assertAlmostEqual(pair['slope_Nm_s_rad'][0], 1.02**2*12/9)

    def test_opposite_errors_cannot_hide_across_axles_or_sides(self):
        for a, b in [('long_slip_m_s_FR', 'long_slip_m_s_RR'),
                     ('lat_slip_m_s_FL', 'lat_slip_m_s_FR')]:
            rows = [list(row) for row in self.rows]
            for row in rows:
                if row[2] == 'left':
                    row[HEADER.index(a)] += .001
                    row[HEADER.index(b)] -= .001
            result = analyze(rows, *BOUNDS)
            self.assertFalse(result['paired_consistent'])
            self.assertIsNone(result['response_rad_s_per_Nm'])
            self.assertIsNone(result['slope_Nm_s_rad'])

    def test_axle_shift_blocks_fit_even_with_same_total(self):
        rows = [list(row) for row in self.rows]
        for row in rows:
            if row[2] == 'right':
                row[HEADER.index('normal_N_FL')] += 3.
                row[HEADER.index('normal_N_RL')] -= 3.
        result = analyze(rows, *BOUNDS)
        self.assertFalse(result['paired_consistent'])
        np.testing.assert_allclose(result['axle_left_minus_right_N'], [-3, 3], atol=1e-4)

    def test_missing_mixed_or_invalid(self):
        with self.assertRaises(ValueError):
            analyze(self.rows[:-1], *BOUNDS)
        for key, bad in [('source', 'measured'), ('setup', 'other'), ('time_us', 1000001),
                         ('valid', 0), ('saturated', 1), ('clipped', 1), ('track_m', .7),
                         ('normal_N_FL', 0.), ('heading_rad', np.nan), ('shaft_Nm_FR', np.inf),
                         ('radius_m_FL', -.14), ('target_rad_s_RR', .42)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                analyze(self.edit(key, bad), *BOUNDS)

    def test_mirror_rejects_mismatched_forward_speed(self):
        rows = [list(row) for row in self.rows]
        for row in rows:
            if row[2] == 'right':
                for wheel in ['FL', 'FR', 'RL', 'RR']:
                    row[HEADER.index('target_rad_s_'+wheel)] += .1
        with self.assertRaisesRegex(ValueError, 'mirrored'):
            analyze(rows, *BOUNDS)

    def test_uncertain_or_invalid_excitation(self):
        for limits in [(10., .1), (.02, 10.), (-1., .1), (np.nan, .1)]:
            with self.assertRaises(ValueError):
                analyze(self.rows, *limits, .0001, 1.)

    def test_csv_requires_bounds_and_exact_header(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'pair.csv'
            argv = ['steering_mirror.py', '--csv', str(path)]
            with path.open('w', newline='') as stream:
                csv.writer(stream).writerows([HEADER, *self.rows])
            with patch('sys.argv', argv), redirect_stdout(StringIO()):
                self.assertEqual(main(), 1)
            argv.extend(['--bounds', *map(str, BOUNDS)])
            with patch('sys.argv', argv), redirect_stdout(StringIO()) as out:
                self.assertEqual(main(), 0)
                self.assertEqual(json.loads(out.getvalue())['source'], 'simulated')
                path.write_text('wrong\n')
                self.assertEqual(main(), 1)


if __name__ == '__main__':
    unittest.main()
