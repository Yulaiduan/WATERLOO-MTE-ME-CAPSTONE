"""Run python -B -m unittest test_f03_steering on ideal synthetic inertials.

Checks SI motion and torque on a 3:1 transmission. No local CAD or device
connections are required. These regressions cannot establish real gains.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

import numpy as np

from cad.assembly_trials import corner_data
from cad.f03_steering import CASES, InputDrive, evaluate, main
from drive_probe import compile_host, trace
import test_assembly_trials as fixtures


class ShaftSteering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = fixtures.AssemblyTrials()
        cls.addClassCleanup(fixture.doCleanups)
        fixture.setUp()
        cls.data = corner_data(fixture.path, 'belt')
        cls.lib = compile_host()
        cls.windows = {}
        for case, sign in [(key, 1) for key in CASES] + [('input', -1), ('input', 0)]:
            sim = InputDrive(cls.data, .001, case)
            rows = trace(cls.lib, .001, sign, 'elliptic', probe=lambda *_: sim)
            cls.windows[case, sign] = evaluate(sim, rows, sign)['window']
            if (case, sign) == ('input', 1):
                cls.sim, cls.rows = sim, rows

    def test_reaction_at_input_only_and_direct_speed_feedback(self):
        sim = InputDrive(self.data, .001, 'input')
        u = sim.inputs
        sim.target[4:] = .15
        sim._forces()
        f = sim.d.qfrc_applied
        np.testing.assert_allclose(f[u], -4.)
        np.testing.assert_allclose(f[sim.h], sim.support(sim.d.qpos[sim.hq]))
        np.testing.assert_allclose(f[np.r_[sim.k, sim.w]], 0.)
        # Artificially break the constraint for one force evaluation only.
        sim.d.qvel[sim.w] = .5
        sim._forces()
        np.testing.assert_allclose(f[u], -4.)
        sim.d.qvel[u] = -3.
        sim._forces()
        np.testing.assert_allclose(f[u], 0.)

    def test_carrier_speed_compensation_and_clipping(self):
        data = (self.data[0], np.array([[0., 3.], [0., -1.5]]), 'synthetic')
        sim = InputDrive(data, .001, 'input')
        sim.d.qvel[sim.h] = .1
        sim.d.qvel[sim.inputs] = -.3
        sim._forces()
        np.testing.assert_allclose(sim.d.qfrc_applied[sim.inputs], 0., atol=1e-12)
        sim.target[4:] = 3.
        sim._forces()
        self.assertEqual(sim.clips, 4)
        np.testing.assert_allclose(-3.*sim.d.qfrc_applied[sim.inputs], sim.limit)

    def test_nonzero_carrier_changes_hip_response(self):
        data = (self.data[0], np.array([[0., 3.], [0., -1.5]]), 'synthetic')
        left = InputDrive(data, .001, 'input')
        rows = trace(self.lib, .001, 1, 'elliptic', probe=lambda *_: left)
        carried = evaluate(left, rows, 1)['window']
        plain = self.windows['input', 1]
        self.assertGreater(abs(carried['right_minus_left_hip_deg']-plain['right_minus_left_hip_deg']), .1)
        self.assertEqual(plain['mean_abs_carrier_torque_Nm'], 0.)
        self.assertAlmostEqual(carried['mean_abs_carrier_torque_Nm'], 3*carried['mean_abs_input_torque_Nm'])
        self.assertLess(carried['peak_power_error_W'], 1e-4)

    def test_mirrored_and_matched_wheel_servo(self):
        left, right, straight = [self.windows['input', i] for i in (1, -1, 0)]
        self.assertAlmostEqual(left['actual_rad_s'], -right['actual_rad_s'])
        self.assertAlmostEqual(left['right_minus_left_hip_deg'], -right['right_minus_left_hip_deg'])
        self.assertAlmostEqual(left['actual_rad_s'], self.windows['wheel', 1]['actual_rad_s'], places=6)
        self.assertAlmostEqual(straight['actual_rad_s'], 0.)
        self.assertIsNone(straight['overall_fraction'])
        self.assertNotIn('tracking_fraction', straight)

    def test_wrong_target_and_contact_have_different_signatures(self):
        nominal, wrong, weak, scrub = [self.windows[key, 1] for key in CASES[1:]]
        self.assertAlmostEqual(wrong['command_fraction'], .25)
        self.assertAlmostEqual(wrong['mean_mapped_speed_m_s'], .06)
        self.assertAlmostEqual(nominal['command_fraction'], 1.)
        self.assertAlmostEqual(weak['command_fraction'], 1.)
        self.assertLess(weak['tracking_fraction'], scrub['tracking_fraction'])
        self.assertLess(weak['mean_abs_input_torque_Nm'], scrub['mean_abs_input_torque_Nm'])
        self.assertGreater(weak['yaw_fraction_of_delivered'], scrub['yaw_fraction_of_delivered'])
        for w in (nominal, wrong, weak, scrub):
            self.assertAlmostEqual(w['command_fraction']*w['tracking_fraction'],
                                   w['delivered_fraction'], places=6)

    def test_veto_omits_score_even_after_window(self):
        rows = list(self.rows)
        rows[-1] = dict(rows[-1], valid=0, reason='support')
        result = evaluate(self.sim, rows, 1)
        self.assertIsNone(result['window'])
        self.assertEqual(result['veto_s'], rows[-1]['time_s'])

    def test_bad_motor_trace_rejected(self):
        with patch.object(self.sim, 'motor', self.sim.motor[:-1]), self.assertRaisesRegex(ValueError, 'Incomplete'):
            evaluate(self.sim, self.rows, 1)
        bad = np.array(self.sim.motor)
        bad[0, 1, 0] += .1
        with patch.object(self.sim, 'motor', bad), self.assertRaisesRegex(ValueError, 'Misaligned'):
            evaluate(self.sim, self.rows, 1)
        with patch.object(self.sim, 'clips', 1), self.assertRaisesRegex(ValueError, 'clipping'):
            evaluate(self.sim, self.rows, 1)

    def test_invalid_archive_and_ratio(self):
        with self.assertRaisesRegex(ValueError, 'three input turns'):
            InputDrive((self.data[0], np.eye(2), 'invalid'), .001, 'input')
        out = StringIO()
        with patch('sys.argv', ['f03_steering', 'absent.zip', '--mode', 'cad']), redirect_stdout(out):
            self.assertEqual(main(), 1)
        self.assertEqual(json.loads(out.getvalue())['status'], 'blocked')
