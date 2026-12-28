"""Run python -B -m unittest test_assembly_steering for the rolling ZIP probe.

Synthetic six-link data exercise the controller and SI steering results in
both modes. No local assembly, calibrated motor or measured tire data needed.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

import numpy as np

from cad.assembly_steering import Rolling, corner_data, main, score, shafts
from drive_probe import compile_host, trace
import test_assembly_trials as fixtures


class AssemblySteering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = fixtures.AssemblyTrials()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        cls.path = fixture.path
        lib = compile_host()
        cls.runs = {}
        for mode in ('cad', 'belt'):
            data = corner_data(cls.path, mode)
            for direction in (1, -1, 0):
                sim = Rolling(data, .001)
                rows = trace(lib, .001, direction, 'elliptic', probe=lambda *_: sim)
                cls.runs[mode, direction] = score(sim, rows, direction, mode)['window']
                if (mode, direction) == ('cad', 1):
                    cls.sim, cls.rows = sim, rows

    def test_mirrored_turns_and_straight(self):
        for mode in ('cad', 'belt'):
            left, right, straight = [self.runs[mode, i] for i in (1, -1, 0)]
            self.assertAlmostEqual(left['actual_rad_s'], -right['actual_rad_s'])
            self.assertGreater(left['overall_fraction'], 0)
            self.assertAlmostEqual(left['overall_fraction'], left['delivered_fraction']
                                   * left['yaw_fraction_of_delivered'])
            self.assertGreater(left['mean_abs_wheel_torque_Nm'], straight['mean_abs_wheel_torque_Nm'])
            self.assertGreater(straight['mean_rim_m_s'], 0.)
            self.assertAlmostEqual(straight['actual_rad_s'], 0.)
            self.assertIsNone(straight['overall_fraction'])

    def test_signed_joint_rates(self):
        cad, belt = self.runs['cad', 1], self.runs['belt', 1]
        self.assertGreater(cad['mean_shaft_rad_s'], 0.)
        self.assertLess(belt['mean_shaft_rad_s'], 0.)
        # Heavy synthetic rotors give different rim speeds, so test ratios
        # within each run instead of expecting matched response across runs.
        self.assertAlmostEqual(cad['mean_input_rad_s'], -.5*cad['mean_shaft_rad_s'], places=5)
        self.assertAlmostEqual(belt['mean_input_rad_s'], -3*belt['mean_wheel_rad_s'], places=5)
        bad = np.array(self.sim.rates)
        bad[0, 0, 2] = np.nan
        for rates in (self.sim.rates[:-1], bad):
            with self.assertRaisesRegex(ValueError, 'Incomplete shaft'):
                shafts('cad', rates)
        with self.assertRaisesRegex(ValueError, 'disagrees'):
            shafts('belt', self.sim.rates)

    def test_late_veto_removes_whole_score(self):
        rows = self.rows.copy()
        rows[-1] = dict(rows[-1], valid=0, reason='support')
        result = score(self.sim, rows, 1, 'cad')
        self.assertIsNone(result['window'])
        self.assertEqual(result['reason'], 'support')
        self.assertEqual(result['veto_s'], rows[-1]['time_s'])

    def test_reject_wrong_direction_truncation_and_bad_reaction(self):
        with self.assertRaisesRegex(ValueError, 'direction'):
            score(self.sim, self.rows, -1, 'cad')
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            score(self.sim, self.rows[:-1], 1, 'cad')
        with patch.object(self.sim, 'reaction_error', .1), self.assertRaisesRegex(ValueError, 'reaction'):
            score(self.sim, self.rows, 1, 'cad')

    def test_missing_archive_blocks_cli(self):
        out = StringIO()
        with patch('sys.argv', ['assembly_steering', str(self.path.with_name('absent.zip'))]), redirect_stdout(out):
            self.assertEqual(main(), 1)
        self.assertEqual(json.loads(out.getvalue())['status'], 'blocked')
