"""Run python -B test_corner_load.py for offline synthetic N/mm checks.
No physical setup or imported measurements. The outputs are unittest results.
"""
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from corner_load import HEADER, PASSES, analyze, template


def sheet(axle_slope=.05, repeat_shift=.3):
    rows = []
    for cycle, direction in PASSES:
        loads = (80, 130, 180, 230, 280) if cycle == 'fit' else (90, 140, 220, 270)
        for force in (loads if direction == 'load' else reversed(loads)):
            # Separate 20 N/mm linkage and 100 N/mm tire, plus two known offsets.
            axle = 300 - axle_slope * force + (direction == 'unload') * .7
            axle += (cycle == 'repeat') * repeat_shift
            radius = 152 - .01 * force
            rows.append(['FL', 'example', cycle, direction, force, axle, axle + radius])
    return rows


def evaluate(rows):
    stream = io.StringIO()
    csv.writer(stream).writerows([HEADER, *rows])
    stream.seek(0)
    return analyze(stream)


class CornerLoad(unittest.TestCase):
    def test_separates_tire_and_linkage(self):
        r = evaluate(sheet())
        self.assertEqual(r['common_load_N'], [90, 270])
        self.assertEqual(r['reference_N'], 180)
        self.assertEqual(r['warnings'], [])
        for key, stiffness in zip(('hip_to_axle', 'loaded_radius', 'hip_to_plate'),
                                  (20, 100, 1 / .06)):
            curve = r['lengths'][key]
            for direction in ('load', 'unload'):
                self.assertAlmostEqual(curve[direction]['effective_N_per_mm'], stiffness)
                self.assertAlmostEqual(curve[direction]['fit_rmse_mm'], 0.)
            self.assertAlmostEqual(curve['unload_minus_load_mm'],
                                   0. if key == 'loaded_radius' else .7)

    def test_repeat_is_held_out(self):
        baseline, changed = (evaluate(sheet(repeat_shift=d)) for d in (0., 1.5))
        for r in (baseline, changed):
            self.assertAlmostEqual(r['lengths']['hip_to_axle']['load']['length_at_reference_mm'], 291.)
        self.assertAlmostEqual(changed['lengths']['hip_to_plate']['unload']['repeat_rmse_mm'], 1.5)
        self.assertAlmostEqual(changed['lengths']['loaded_radius']['load']['repeat_peak_abs_mm'], 0.)

    def test_no_positive_stiffness_for_unresolved_response(self):
        for slope in (0., -.01):
            r = evaluate(sheet(axle_slope=slope))
            self.assertTrue(r['warnings'])
            self.assertIsNone(r['lengths']['hip_to_axle']['unload']['effective_N_per_mm'])

    def test_no_extrapolation(self):
        rows = sheet()
        rows[10][4] = 79.
        with self.assertRaisesRegex(ValueError, 'Repeat loads'):
            evaluate(rows)

    def test_rejects_mixed_or_invalid_measurements(self):
        for col, value in [(0, 'FR'), (1, ''), (1, 'modified'), (2, 'repeat'),
                           (3, 'return'), (4, 80), (4, -20), (5, float('nan')),
                           (5, 0), (6, 50), (6, float('inf'))]:
            with self.subTest(col=col, value=value):
                rows = sheet()
                rows[1][col] = value
                with self.assertRaises(ValueError):
                    evaluate(rows)
        with self.assertRaises(ValueError):
            evaluate(sheet()[:-2])

    def test_rehearse_front_corner(self):
        from virtual_corner import rehearse
        rows, span = rehearse('reference')
        self.assertEqual(len(rows), 20)
        self.assertLess(span['load_N'], .1)
        output = evaluate(rows)
        self.assertEqual(output['setup'], 'simulated_reference')
        curves = output['lengths']
        self.assertAlmostEqual(curves['hip_to_axle']['load']['effective_N_per_mm'], 1.266, delta=.005)
        for direction in ('load', 'unload'):
            def slope(key):
                return curves[key][direction]['compression_mm_per_N']
            self.assertAlmostEqual(slope('hip_to_plate'), slope('hip_to_axle') + slope('loaded_radius'))
            self.assertLess(curves['hip_to_axle'][direction]['repeat_peak_abs_mm'], .2)

    def test_template_preserves_existing_measurements(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'raw'/'FR-load.csv'
            template(path, 'FR')
            with self.assertRaises(FileExistsError):
                template(path, 'FR')
            self.assertEqual(len(path.read_text().splitlines()), 21)
            with self.assertRaises(ValueError):
                analyze(io.StringIO(path.read_text()))


if __name__ == '__main__':
    unittest.main()
