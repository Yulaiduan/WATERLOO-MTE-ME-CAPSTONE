"""Run python -B -m unittest test_assembly_coupling for synthetic gear tests.

Uses SI inertias and signed degree inputs. No real dimensions or drive data.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from cad.assembly_coupling import basis, coupled_model, diagnose, main
from cad.assembly_import import inventory, template
from test_assembly_import import joint, link


class CoupledCorner(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'corner.zip'
        names = ('base', 'upper', 'lower', 'wheel', 'drive', 'shaft')
        self.xml = ('<robot name="example">' + ''.join(map(link, names))
                    + joint('d', 'base', 'drive', 0) + joint('h', 'base', 'upper', 0)
                    + joint('s', 'upper', 'shaft', .5)
                    + joint('k', 'upper', 'lower', 1).replace('axis xyz="1', 'axis xyz="-1')
                    + joint('w', 'lower', 'wheel', -1) + '</robot>')
        self.write(self.xml)
        self.cfg = dict(hip='h', knee='k', wheel='w', drive='d',
                        relations=[['s', 'd', -2.], ['k', 'h', 2.], ['s', 'w', -1.5]],
                        expected_axes={j: [-1 if j == 'k' else 1, 0, 0] for j in 'dhskw'})

    def write(self, xml):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('corner.urdf', xml)

    def independent(self):
        summary, _, moving = inventory(self.path)
        ref = template(summary, moving)
        ref.update(revision='analytic', configuration='test', root_frame='base',
                   reference_source='closed form', hip='h', knee='k', wheel='w',
                   total_kg=6, tolerance=dict.fromkeys(ref['tolerance'], 1e-6), poses=[])
        for name, item in ref['links'].items():
            item.update(instances_kg={name: 1}, com_m=[0, .1, 0],
                        inertia_kg_m2=[.03, .02, .04, 0, 0, 0])
        for h, d in [(30., 0.), (25., 0.), (25., 3.)]:
            z = math.sin(math.radians(h))*1000
            ref['poses'].append(dict(q_deg=dict(h=h, k=2*h, d=d, s=-2*d, w=4*d/3),
                                     hip_mm=[0, 0, 0], knee_mm=[0, 1000*math.cos(math.radians(h)), z],
                                     axle_mm=[0, 0, 2*z], wheel_axis=[1, 0, 0]))
        return ref

    def test_signed_map_and_rank(self):
        model = coupled_model(self.path, **self.cfg)
        p = basis(model, 'h', 'd')
        self.assertEqual((model.nq, model.neq), (5, 3))
        for k, expected in dict(h=[1, 0], d=[0, 1], k=[2, 0], s=[0, -2], w=[0, 4/3]).items():
            np.testing.assert_allclose(p[model.joint(k).id], expected)

    def test_v126_signed_pairwise_ratio_and_input_sweep(self):
        # Exercise the V126 relation directions on the neutral synthetic geometry.
        export = {key: f'revolute_{i}' for i, key in enumerate('dhskw', 1)}
        source = self.xml
        for key, new in export.items():
            source = source.replace(f'joint name="{key}"', f'joint name="{new}"')
        self.write(source)
        r1, r2, r3, r4, r5 = export.values()
        report = diagnose(self.path, hip=r2, drive=r1, knee=r4, wheel=r5,
                          relations=[[r3, r1, -2], [r4, r2, 2], [r3, r5, -1.5]])
        for dimension, desired in (('lift', {r1: 0, r2: -5, r3: 0, r4: -10, r5: 0}),
                                   ('spin', {r1: 10, r2: 0, r3: -20, r4: 0, r5: 40/3})):
            sweep = report[dimension]
            delta = np.subtract(sweep[-1]['q_deg'], sweep[0]['q_deg'])
            np.testing.assert_allclose(delta, [desired[name] for name in report['joints']], atol=1e-10)
            np.testing.assert_allclose(sweep[0]['wheel_spin_per_input'], [-1, 4/3], atol=1e-10)

    def test_signed_lift_and_torque(self):
        report = diagnose(self.path, **self.cfg, reference=self.independent(), angle_tolerance_deg=.01)
        self.assertEqual(report['relation_evidence'], 'consistent with supplied poses')
        self.assertEqual(len(report['lift']), 11)
        self.assertEqual(report['rank'], 3)
        dz = math.sin(math.radians(25))-.5
        self.assertAlmostEqual(report['axle_delta_mm'][2], 2000*dz)
        self.assertAlmostEqual(report['lift_work_J'], 3.5*9.81*dz)
        middle = report['lift'][5]
        self.assertAlmostEqual(middle['hold_Nm'][0], 3.5*9.81*math.cos(math.radians(27.5)))
        self.assertAlmostEqual(middle['inertia_kg_m2'][1][1], .04*(1+4+16/9))
        self.assertLess(report['spin_axle_drift_mm'], 1e-9)

    def test_forward_trials_cover_both_inputs(self):
        report = diagnose(self.path, **self.cfg)
        self.assertEqual(report['relation_evidence'], 'no complete independent angle dataset supplied')
        self.assertEqual(len(report['forward_trials']), 4)
        for trial in report['forward_trials']:
            self.assertLess(trial['max_gear_error_rad'], 1e-5)
            index = report['input_order'].index(trial['input'])
            expected = np.array(report['basis'])[:, index]*.2
            np.testing.assert_allclose(trial['final_rates_rad_s'], expected, atol=1e-3)

    def test_omitted_dynamics_detected(self):
        with patch('cad.assembly_coupling.mj.mj_step', return_value=None):
            with self.assertRaisesRegex(ValueError, 'velocity tracking'):
                diagnose(self.path, **self.cfg)

    def test_reciprocal_constraint_rank_loss(self):
        self.cfg['relations'][-1] = ['d', 's', -.5]
        with self.assertRaisesRegex(ValueError, 'rank loss'):
            coupled_model(self.path, **self.cfg)

    def test_invalid_ratios(self):
        for ratio in (0, None, False, float('nan'), float('inf')):
            self.cfg['relations'][0][2] = ratio
            with self.assertRaises(ValueError):
                coupled_model(self.path, **self.cfg)

    def test_axis_direction(self):
        self.cfg['expected_axes']['k'] = [1, 0, 0]
        with self.assertRaisesRegex(ValueError, 'signed axis'):
            coupled_model(self.path, **self.cfg)

    def test_ancestry(self):
        self.write(self.xml.replace('parent link="lower"', 'parent link="base"'))
        with self.assertRaisesRegex(ValueError, 'must descend'):
            coupled_model(self.path, **self.cfg)

    def test_missing_drive_excitation(self):
        ref = self.independent()
        ref['poses'].pop()
        with self.assertRaisesRegex(ValueError, 'independent signed'):
            diagnose(self.path, **self.cfg, reference=ref, angle_tolerance_deg=.01)

    def test_carrier_terms_cancel_absolute_wheel_spin_under_lift(self):
        self.cfg['relations'] = [['k', 'h', 2.], {'s': 1., 'h': .5, 'd': -.5},
                                 {'w': 1., 'k': -2/3, 's': -2/3}]
        deltas = [dict(h=-5., d=0., k=-10., s=2.5, w=-5.),
                  dict(h=0., d=3., k=0., s=1.5, w=1.)]
        result = diagnose(self.path, **self.cfg, measured_changes_deg=deltas, angle_tolerance_deg=.01)
        self.assertIn('Absolute zero unverified', result['relation_evidence'])
        for row in result['lift']:
            np.testing.assert_allclose(row['wheel_spin_per_input'], [0, 1/3], atol=1e-9)
        deltas[0]['s'] = -2.5
        with self.assertRaisesRegex(ValueError, 'ratio disagrees'):
            diagnose(self.path, **self.cfg, measured_changes_deg=deltas, angle_tolerance_deg=.01)

    def test_bad_carrier(self):
        for row in ({'s': 1.}, {'s': 1., 'bad': 2.}, {'s': 1., 'd': float('inf')}):
            self.cfg['relations'][0] = row
            with self.assertRaises(ValueError):
                coupled_model(self.path, **self.cfg)

    def test_change_must_constrain_both_input_axes(self):
        delta = dict(h=5., d=0., k=10., s=0., w=0.)
        with self.assertRaisesRegex(ValueError, 'independent signed'):
            diagnose(self.path, **self.cfg, measured_changes_deg=[delta, delta], angle_tolerance_deg=.01)
        with self.assertRaisesRegex(ValueError, 'covering every joint'):
            diagnose(self.path, **self.cfg, measured_changes_deg=[delta, {}], angle_tolerance_deg=.01)

    def test_intermediate_shaft_reversal_with_same_wheel_sign(self):
        self.cfg['relations'][0][-1] *= -1
        self.cfg['relations'][2][-1] *= -1
        with self.assertRaisesRegex(ValueError, 'ratio disagrees'):
            diagnose(self.path, **self.cfg, reference=self.independent(), angle_tolerance_deg=.01)

    def test_cli_rejects_out_of_range_sweep(self):
        self.write(self.xml.replace('upper="2"', 'upper="0.2"'))
        cfg = self.path.with_suffix('.json')
        cfg.write_text(json.dumps(self.cfg))
        with patch('sys.argv', ['probe', str(self.path), str(cfg)]):
            with redirect_stdout(StringIO()) as result:
                self.assertEqual(main(), 1)
        self.assertIn('outside exported limits', json.loads(result.getvalue())['reason'])


if __name__ == '__main__':
    unittest.main()
