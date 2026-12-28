"""python -B test_actuator_fit.py checks offline shaft drag inference.
Synthetic rad/s and N m only. No actuator, load fixture or hardware validation.
"""
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from actuator_fit import DIRECTIONS, HEADER, SPLITS, fit, template


def synthetic():
    rows = []
    for split in SPLITS:
        for level, speed in zip('ABC', (1., 3., 5.)):
            for direction, sign in DIRECTIONS.items():
                torque = .06 + sign*(.42 + .037*speed)
                if split == 'repeat':
                    torque += .03
                rows.append(['FL-output', split+'-run', split, level, direction, sign*speed, torque])
    return rows


def solve(rows):
    stream = io.StringIO()
    csv.writer(stream).writerows([HEADER, *rows])
    stream.seek(0)
    return fit(stream)


class TestActuatorFit(unittest.TestCase):
    def test_drag_and_independent_repeat(self):
        rows = synthetic()
        result = solve(reversed(rows))
        self.assertAlmostEqual(result['coulomb_Nm'], .42)
        self.assertAlmostEqual(result['viscous_Nm_s_rad'], .037)
        self.assertAlmostEqual(result['offset_Nm'], .06)
        self.assertAlmostEqual(result['scores']['fit']['rms_Nm'], 0)
        self.assertAlmostEqual(result['scores']['repeat']['rms_Nm'], .03)
        self.assertEqual(result['warnings'], [])
        rows[-1][-1] += 10.
        changed = solve(rows)
        self.assertAlmostEqual(changed['coulomb_Nm'], result['coulomb_Nm'])
        self.assertGreater(changed['scores']['repeat']['peak_abs_Nm'], 10.)

    def test_template_is_blank_and_exclusive(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'drag.csv'
            template(path, 'FL-output')
            with path.open(newline='') as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[0], HEADER)
            self.assertEqual(len(rows), 13)
            self.assertTrue(all(r[-2:] == ['', ''] for r in rows[1:]))
            with self.assertRaises(FileExistsError):
                template(path, 'FL-output')

    def test_bad_records(self):
        for col, value in ((0, 'FR-output'), (1, ''), (5, 0), (5, -1), (6, 'nan'), (5, 'inf')):
            rows = synthetic()
            rows[0][col] = value
            with self.assertRaises(ValueError):
                solve(rows)
        rows = synthetic()
        for invalid in [rows[:-1], rows + [rows[0]], [r for r in rows if r[4] == 'positive']]:
            with self.assertRaises(ValueError):
                solve(invalid)
        for row in rows:
            row[1] = 'same'
        with self.assertRaises(ValueError):
            solve(rows)

    def test_unidentifiable_drag(self):
        for variation in (0., .0001):
            rows = synthetic()
            for row in rows:
                row[5] = DIRECTIONS[row[4]] * (1. + variation*abs(row[5]))
            with self.assertRaises(ValueError):
                solve(rows)

    def test_mismatched_repeat_flagged(self):
        rows = synthetic()
        rows[6][5], rows[8][5] = rows[8][5], rows[6][5]
        self.assertTrue(solve(rows)['warnings'])

    def test_negative_drag_flagged(self):
        rows = synthetic()
        for row in rows:
            row[6] *= -1
        self.assertTrue(solve(rows)['warnings'])


if __name__ == '__main__':
    unittest.main()
