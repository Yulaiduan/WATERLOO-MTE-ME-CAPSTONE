"""Run python -B -m unittest test_f03_balance without any private CAD export.

Check signed speed and torque balances in SI units on synthetic inertials.
No connection to hardware or measurements of real motors or tires.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

import numpy as np

from cad.f03_balance import Turn, main, measure, predict, response
from drive_probe import compile_host, trace
from sim.plant import RADIUS
from steering_budget import START, geometry
from test_f03_trials import data


class Balance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lib = compile_host()
        cls.dim = geometry()
        cls.cases = {}
        for name, weak, lateral, sign in [('reference', False, .70, 1), ('weak', True, .70, 1),
                                          ('scrub', False, .85, 1), ('both', True, .85, -1),
                                          ('sliding', False, .07, 1)]:
            sim = Turn(data('belt'), .001, weak, lateral, 1, .75 if sign < 0 else 1.)
            rows = trace(lib, .001, sign, 'elliptic', probe=lambda *_: sim)
            cls.cases[name] = measure(sim, rows, sign, cls.dim)
            if name == 'reference':
                cls.sim, cls.rows = sim, rows

    def test_balance_and_known_input_gain(self):
        for name, gain in [('reference', 12.), ('weak', 8.), ('scrub', 12.), ('both', 8.)]:
            case = self.cases[name]
            c = case['response_rad_s_per_Nm']
            self.assertAlmostEqual(c['drive'], (RADIUS/self.dim[0])**2/gain)
            self.assertAlmostEqual(sum(c.values())*case['moment_Nm'], case['command_rad_s'])
            self.assertLess(max(case['contact_fractional_error'].values()), .01)

    def test_predict_both_from_independent_left_turns(self):
        weak, scrub, both = (self.cases[k] for k in ('weak', 'scrub', 'both'))
        self.assertAlmostEqual(both['command_rad_s'], -.3)
        pred = predict(-.3, weak['response_rad_s_per_Nm'], scrub['response_rad_s_per_Nm'])
        for k, estimate in pred.items():
            self.assertLess(estimate, 0)
            self.assertLess(abs(estimate/both[k] - 1), .005)

    def test_invalid_or_reversed_response(self):
        for bad in [0., np.nan, -20.]:
            with self.assertRaises(ValueError):
                response(.4, .02, .01, bad)
        with self.assertRaises(ValueError):
            response(.4, .02, .03, 20.)
        with self.assertRaises(ValueError):
            predict(.4, {'drive': .2}, {'longitudinal': 0., 'lateral': .1})

    def test_saturated_tires_excluded(self):
        r = self.cases['sliding']
        self.assertGreaterEqual(r['peak_use'], .999)
        self.assertNotIn('response_rad_s_per_Nm', r)
        self.assertIn('excluded', r)

    def test_missing_or_reversed_slip(self):
        for value, message in [(None, 'Missing slip'), (1., 'Steady balance')]:
            rows = list(self.rows)
            rows[START] = dict(rows[START], long_slip_m_s_FL=value)
            with self.assertRaisesRegex(ValueError, message):
                measure(self.sim, rows, 1, self.dim)

    def test_incomplete_trace(self):
        with self.assertRaisesRegex(ValueError, 'Missing slip'):
            measure(self.sim, self.rows[:START], 1, self.dim)

    def test_late_veto(self):
        rows = list(self.rows)
        rows[-1] = dict(rows[-1], valid=0, reason='support')
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            measure(self.sim, rows, 1, self.dim)

    def test_wrong_carrier_or_missing_archive(self):
        with self.assertRaisesRegex(ValueError, 'moving belts'):
            Turn(data('cad'), .001, False, .7, 1, 1.)
        out = StringIO()
        with redirect_stdout(out), patch('sys.argv', ['f03_balance', 'absent.zip']):
            self.assertEqual(main(), 1)
        self.assertEqual(json.loads(out.getvalue())['status'], 'blocked')


if __name__ == '__main__':
    unittest.main()
