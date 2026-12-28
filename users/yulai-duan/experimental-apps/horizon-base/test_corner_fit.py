"""Run python -B test_corner_fit.py for synthetic corner-fit checks.

Paired CSV angles (deg) and heights (mm) produce signed ratios, residuals and
travel. These checks exercise file handling and arithmetic only, with no hardware.
"""
import csv
import io
from pathlib import Path
import tempfile
import unittest

from corner_fit import HEADER, POSES, fit, template


def samples():
    # Nonzero offsets, unequal spans, correlated inputs and a known return gap.
    rows = []
    for pose, (h, d) in zip(POSES, [(0, 0), (-6, 0), (8, 0), (0, -120), (0, 720)]):
        for direction, sign in [('return', 1), ('out', -1)]:
            hip, drive = 140 + h + .1*sign, 95 + d - .2*sign
            wheel = 7 - .375*hip + .25*drive + .5*sign
            rows.append(['RL', pose, direction, hip, drive, wheel, 300 + 2*h + .25*sign])
    return rows


def analyze(rows):
    stream = io.StringIO()
    csv.writer(stream).writerows([HEADER, *rows])
    stream.seek(0)
    return fit(stream)


class CornerTests(unittest.TestCase):
    def test_slopes_offset_and_travel(self):
        r = analyze(samples())
        self.assertEqual(r['corner'], 'RL')
        self.assertAlmostEqual(r['wheel_per_hip'], -.375)
        self.assertAlmostEqual(r['wheel_per_drive'], .25)
        self.assertAlmostEqual(r['wheel_offset_deg'], 7)
        self.assertAlmostEqual(r['axle_travel_mm'], 28)
        self.assertAlmostEqual(r['poses']['hip_a']['axle_from_reference_mm'], -12)
        self.assertAlmostEqual(r['poses']['hip_b']['axle_from_reference_mm'], 16)
        self.assertFalse(r['warnings'])

    def test_return_gap_corrects_input_mismatch(self):
        r = analyze(samples()[::-1])
        self.assertAlmostEqual(r['wheel_rms_deg'], .5)
        self.assertAlmostEqual(r['wheel_peak_abs_deg'], .5)
        for pose in r['poses'].values():
            self.assertAlmostEqual(pose['wheel_return_residual_deg'], 1)
            self.assertAlmostEqual(pose['axle_return_mm'], .5)

    def test_bad_input(self):
        for field, value in [(0, 'FL'), (0, '?'), (1, ''), (2, 'back'),
                             (3, 'nan'), (4, 'inf'), (5, ''), (6, '-inf')]:
            rows = samples()
            rows[-1][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                analyze(rows)

    def test_structure(self):
        rows = samples()
        for bad in [[], rows[:6], rows[2:], rows[:-1], rows + rows[:1], rows + [['RL']]]:
            with self.assertRaises(ValueError):
                analyze(bad)
        for row in rows:
            if row[1].startswith('drive_'):
                row[3:5] = [140, 95]
        with self.assertRaisesRegex(ValueError, 'distinct'):
            analyze(rows)
        with self.assertRaises(ValueError):
            fit(io.StringIO('hip_deg,wheel_deg\n'))

    def test_inadequate_excitation(self):
        for column, transform in [(3, lambda r: 8), (4, lambda r: 20),
                                  (4, lambda r: r[3]*10 + .001*r[4]),
                                  (3, lambda r: r[3] + (4 if r[2] == 'return' else 0))]:
            rows = samples()
            for row in rows:
                row[column] = transform(row)
            with self.assertRaises(ValueError):
                analyze(rows)

    def test_flat_measurements_warn(self):
        rows = samples()
        for row in rows:
            row[5:] = [5, 10]
        self.assertEqual(len(analyze(rows)['warnings']), 2)

    def test_template_is_blank_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'results' / 'FR.csv'
            template(path, 'FR')
            with self.assertRaises(FileExistsError):
                template(path, 'FL')
            with path.open(newline='') as stream:
                header, *rows = csv.reader(stream)
            self.assertEqual(header, HEADER)
            self.assertEqual(len(rows), 10)
            self.assertTrue(all(r[0] == 'FR' and r[3:] == ['']*4 for r in rows))
            with self.assertRaises(ValueError):
                analyze(rows)


if __name__ == '__main__':
    unittest.main()
