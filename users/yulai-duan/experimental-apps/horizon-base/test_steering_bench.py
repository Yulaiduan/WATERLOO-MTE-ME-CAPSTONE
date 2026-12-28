"""Run python -B -m unittest test_steering_bench for CSV and V4 checks.

Verify SI-unit slopes, rejection of incomplete measurements, split integrity
and discrimination of controlled perturbations. No hardware measurements.
"""
import csv
import io
import unittest

from steering_bench import HEADER, NAMES, analyze, example, load_csv


def records():
    for run, amplitude in [('fit1', 1), ('fit2', 2), ('mirror', -1)]:
        for t in (0, 5000, 10000):
            for i, wheel in enumerate(NAMES):
                front = i < 2
                slip = (.002 if front else -.002)*amplitude
                force = -(10000 if front else 14000)*slip
                error = (.1 if i % 2 else -.1)*amplitude
                yield ['simulated', 'test', run, 'check' if amplitude < 0 else 'fit',
                       t, wheel, 180 if front else 215, force, slip, .2, 2., (2+error)*.2, 7*error]


class SteeringBench(unittest.TestCase):
    def test_csv_known_coefficients_and_mirrored_signs(self):
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        writer.writerows(records())
        stream.seek(0)
        result = load_csv(stream)
        self.assertEqual(result['source'], 'simulated')
        self.assertEqual(result['command_mirrors'], {'mirror': ['fit1']})
        for name, value in [('front', 10000), ('rear', 14000)]:
            axle = result[name]
            self.assertAlmostEqual(axle['lateral_N_s_m'], value)
            self.assertAlmostEqual(axle['drive_Nm_s_rad'], 7)
            mirror = axle['runs']['mirror']
            self.assertAlmostEqual(mirror['force_mae_N'], 0)
            self.assertAlmostEqual(mirror['torque_mae_Nm'], 0)
            self.assertAlmostEqual(mirror['target_delta_m_s'], -.04)
            self.assertAlmostEqual(mirror['rim_delta_m_s'], 0)

    def test_check_data_never_changes_fit(self):
        rows = list(records())
        for r in rows:
            if r[3] == 'check':
                r[7] += 20
                r[12] -= 3
        front = analyze(rows)['front']
        self.assertAlmostEqual(front['lateral_N_s_m'], 10000)
        self.assertAlmostEqual(front['drive_Nm_s_rad'], 7)
        self.assertAlmostEqual(front['runs']['mirror']['force_mae_N'], 20)
        self.assertAlmostEqual(front['runs']['mirror']['torque_mae_Nm'], 3)

    def test_holdout_requires_two_informative_predictors_per_axle(self):
        for pair in (NAMES[:2], NAMES[2:]):
            for field in ('slip_m_s', 'error_rad_s'):
                rows = list(records())
                for r in rows:
                    if r[3] != 'check' or r[5] not in pair:
                        continue
                    if field == 'slip_m_s':
                        r[7], r[8] = 0., 0.
                    else:
                        r[10], r[12] = r[11]/r[9]+1e-15, 0.
                with self.assertRaisesRegex(ValueError, f'holdout mirror has no {field}'):
                    analyze(rows)

    def test_distinct_fit_demand_per_axle(self):
        rows = list(records())
        for r in rows:
            if r[2] == 'fit2' and r[5] in NAMES[2:]:
                error = r[11]/r[9]-r[10]
                r[11] -= r[9]*error/2
                r[10] -= error/2
        with self.assertRaisesRegex(ValueError, 'rear requires distinct commanded'):
            analyze(rows)

    def test_command_coverage_is_separate_from_matching_a_mirror(self):
        for scale, label in [(1, 'matched_magnitude'), (1.5, 'interpolation'), (3, 'extrapolation')]:
            rows = list(records())
            for r in rows:
                if r[3] == 'check':
                    r[11] = .6 + scale*(r[11]-.4)
            result = analyze(rows)
            self.assertEqual(result['command_mirrors']['mirror'], [])
            self.assertEqual(result['front']['runs']['mirror']['target_coverage'], label)

    def test_incomplete_and_nonmonotonic_traces(self):
        rows = list(records())
        for bad in (rows[1:], rows[:-1], [rows[0]]+rows, rows[4:8]+rows[:4]+rows[8:],
                    [r[:4]+[10001]+r[5:] if r[4] == 10000 and r[2] == 'fit1' else r for r in rows]):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                analyze(bad)
        with self.assertRaisesRegex(ValueError, 'header'):
            load_csv(io.StringIO('source,spin_rpm\n'))

    def test_invalid_source_setup_split_wheel_and_units(self):
        for col, value in [(0, 'measured'), (1, 'other'), (3, 'check'), (5, 'R'),
                           (6, 0), (7, float('nan')), (8, float('inf')), (9, -1), (10, '')]:
            rows = list(records())
            rows[0][col] = value
            with self.subTest(col=col), self.assertRaises(ValueError):
                analyze(rows)

    def test_reject_poor_excitation_reused_direction_or_inverted_fit(self):
        for col, func in [(8, lambda r: .001), (11, lambda r: .2),
                          (7, lambda r: -r[7]), (12, lambda r: -r[12])]:
            rows = list(records())
            for row in rows:
                row[col] = func(row)
            with self.subTest(col=col), self.assertRaises(ValueError):
                analyze(rows)
        with self.assertRaisesRegex(ValueError, 'mirrored check'):
            analyze([r for r in records() if r[3] == 'fit'])
        with self.assertRaisesRegex(ValueError, 'right check'):
            analyze([r[:11]+[.8-r[11], r[12]] if r[3] == 'check' else r for r in records()])

    def test_v4_contact_and_drive_perturbations(self):
        report = analyze(example())
        self.assertEqual(len(report['samples_per_wheel']), 7)
        self.assertEqual(report['command_mirrors']['right100'], ['left100'])
        self.assertEqual(report['command_mirrors']['right75'], [])
        self.assertEqual(set(report['samples_per_wheel'].values()), {200})
        self.assertGreater(report['rear']['fit_mean_load_N']-report['front']['fit_mean_load_N'], 30)
        for name in ('front', 'rear'):
            axle = report[name]
            self.assertAlmostEqual(axle['drive_Nm_s_rad'], 12, places=4)
            runs = axle['runs']
            self.assertAlmostEqual(runs['right100']['rim_delta_m_s'], -runs['left100']['rim_delta_m_s'], places=6)
            base = runs['right75']
            self.assertLess(base['force_mae_N'], .01)
            self.assertLess(base['torque_mae_Nm'], .001)
            contact, gain = runs['right75_stiffer_contact'], runs['right75_lower_gain']
            self.assertGreater(contact['force_mae_N'], 30)
            self.assertLess(contact['torque_mae_Nm'], .001)
            self.assertLess(gain['force_mae_N'], .01)
            self.assertGreater(gain['torque_mae_Nm'], 2)
            for changed in (contact, gain):
                self.assertLess(abs(changed['rim_delta_m_s']), abs(base['rim_delta_m_s']))
