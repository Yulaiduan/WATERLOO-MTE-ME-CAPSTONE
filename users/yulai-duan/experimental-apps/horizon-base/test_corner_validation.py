"""Run python -B test_corner_validation.py to check the offline corner index.

Synthetic CSV holds in N and mm exercise prediction, endpoint uncertainty and
metadata checks. The unittest results say nothing about a physical fixture.
"""
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import corner_load
import corner_validation as cv


class CornerValidation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.index = list(cv.example())
        self.sheet(0)
        self.sheet(1, shift=-6, repeat_shift=1, offset=2)
        self.sheet(2, shift=-9)

    def sheet(self, run, shift=0, repeat_shift=0, offset=0, copy=False):
        name, corner, setup = self.index[run][:3]
        with (self.folder / name).open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(corner_load.HEADER)
            for cycle, direction in corner_load.PASSES:
                loads = [100, 150, 200] if cycle == 'fit' or copy else [110, 155, 190]
                if direction == 'unload':
                    loads.reverse()
                for f in loads:
                    f += offset
                    axle = 350 - f/10 + shift + (direction == 'unload') * 2
                    axle += repeat_shift if cycle == 'repeat' else 0
                    radius = 145 - .0016 * f
                    writer.writerow([corner, setup, cycle, direction, f, axle, axle + radius])

    def test_matches_force_and_direction_and_never_refits_on_repeat(self):
        ref, drive, spring = cv.validate(self.folder, self.index)['reports']
        self.assertIsNone(ref['changed'])
        self.assertEqual(drive['changed'], 'drive_mode')
        self.assertEqual(spring['changed'], 'spring_setting')
        for direction in ('load', 'unload'):
            d = drive['lengths']['hip_to_axle'][direction]
            self.assertAlmostEqual(d['own_peak_mm'], 1)
            self.assertAlmostEqual(d['reference_peak_mm'], 5)
            self.assertAlmostEqual(d['measured_minus_reference_mean_mm'], -5)
            self.assertAlmostEqual(spring['lengths']['hip_to_plate'][direction]['reference_peak_mm'], 9)
            self.assertAlmostEqual(drive['lengths']['loaded_radius'][direction]['reference_peak_mm'], 0)

    def test_two_ends_and_both_length_gauges(self):
        r = cv.validate(self.folder, self.index[:1])['reports'][0]
        for direction in ('load', 'unload'):
            d = r['lengths']['hip_to_axle'][direction]['fit']
            self.assertAlmostEqual(d['compression_mm'], 10)
            low, high = d['secant_N_per_mm']
            self.assertAlmostEqual(low, 99.8 / 10.1)
            self.assertAlmostEqual(high, 100.2 / 9.9)
            self.assertIsNone(r['lengths']['loaded_radius'][direction]['repeat']['secant_N_per_mm'])
        self.assertTrue(r['warnings'])

    def test_identical_values_flagged_even_with_distinct_ids(self):
        self.sheet(0, copy=True)
        r = cv.validate(self.folder, self.index[:1])['reports'][0]
        self.assertIn('Identical load passes, verify independent acquisition', r['warnings'])

    def test_unresolved_force_span(self):
        self.index[0][-3] = '50'
        r = cv.validate(self.folder, self.index[:1])['reports'][0]
        self.assertIsNone(r['lengths']['hip_to_axle']['load']['fit']['secant_N_per_mm'])

    def test_rejects_mixed_or_missing_metadata(self):
        for key, value in [('assembly', 'other'), ('corner', 'RR'), ('drive_mode', 'kp350'),
                           ('spring_setting', 'changed_too'), ('setup', 'other'),
                           ('repeat_id', self.index[1][6]), ('fit_id', self.index[0][7]),
                           ('force_error_N', 'NaN'), ('plate_error_mm', '0'),
                           ('axle_error_mm', '-1'), ('assembly', ' '), ('file', '../other.csv')]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                row = self.index[1].copy()
                row[cv.HEADER.index(key)] = value
                cv.validate(self.folder, [self.index[0], row])
        for rows in ([], [self.index[0][:-1]], self.index * 2):
            with self.assertRaises(ValueError):
                cv.validate(self.folder, rows)

    def test_outside_reference_even_within_own_fit(self):
        self.sheet(1, offset=11)
        with self.assertRaisesRegex(ValueError, 'outside reference'):
            cv.validate(self.folder, self.index)

    def test_index_cli_and_exclusive_creation(self):
        index = self.folder / 'runs.csv'
        with patch('sys.argv', ['corner_validation.py', '--template', str(index)]):
            cv.main()
            with self.assertRaises(SystemExit), patch('sys.stderr', io.StringIO()):
                cv.main()
        with index.open('a', newline='') as stream:
            csv.writer(stream).writerows(self.index)
        with patch('sys.argv', ['corner_validation.py', str(index)]), patch('sys.stdout', io.StringIO()) as output:
            cv.main()
            self.assertIn('"reference_setup": "simulated_reference"', output.getvalue())


if __name__ == '__main__':
    unittest.main()
