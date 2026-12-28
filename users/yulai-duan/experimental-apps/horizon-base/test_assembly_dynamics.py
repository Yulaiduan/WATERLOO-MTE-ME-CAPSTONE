"""Run python -B -m unittest test_assembly_dynamics for the corner energy audit.

Analytic two-link URDF in SI units with signed degree input. Tests compare
gravity terms and kinetic energy projections, without physical hardware.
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

from cad.assembly_dynamics import inspect, main
from cad.assembly_import import inventory, template
from test_assembly_import import joint, link


class CornerEnergy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'arm.zip'
        self.guide = ['h', 'k', 'w']
        self.urdf = ('<robot name="test">' + ''.join(map(link, ['base', 'upper', 'lower', 'rim']))
                     + joint('h', 'base', 'upper', 0) + joint('k', 'upper', 'lower', 1)
                     + joint('w', 'lower', 'rim', 1) + '</robot>')
        self.write(self.urdf)
        summary, _, moving = inventory(self.path)
        self.ref = template(summary, moving)
        self.ref.update(revision='analytic', configuration='rig', root_frame='base xyz',
                        reference_source='hand calculation', hip='h', knee='k', wheel='w',
                        total_kg=4, tolerance=dict.fromkeys(self.ref['tolerance'], 1e-6))
        for name, item in self.ref['links'].items():
            item.update(instances_kg={name: 1}, com_m=[0, .1, 0],
                        inertia_kg_m2=[.03, .02, .04, 0, 0, 0])
        for pose, angle, y, z in zip(self.ref['poses'], (0, 90), (1000, 0), (0, 1000)):
            pose.update(q_deg=dict(h=angle, k=-angle, w=0), hip_mm=[0, 0, 0],
                        knee_mm=[0, y, z], axle_mm=[0, y+1000, z], wheel_axis=[1, 0, 0])

    def write(self, source):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('arm.urdf', source)

    def test_closed_form(self):
        report = inspect(self.path, reference=self.ref)
        self.assertEqual(report['status'], 'inspection only')
        self.assertAlmostEqual(report['hip_subtree_kg'], 3)
        segment, = report['segments']
        self.assertAlmostEqual(segment['axle_rise_mm'], 1000.)
        self.assertAlmostEqual(segment['lift_work_J'], 2.1 * 9.81)
        # The lower and rim links translate together. Only the upper link rotates.
        self.assertEqual(len(segment['samples']), 11)
        for row in segment['samples']:
            h = math.radians(row['hip_deg'])
            self.assertAlmostEqual(row['effective_inertia_kg_m2'], 2 + .1**2 + .03)
            self.assertAlmostEqual(row['hold_Nm'], 2.1 * 9.81 * math.cos(h))
            self.assertAlmostEqual(row['com_m'][2], 2.1 * math.sin(h) / 4)

    def test_reverse_path(self):
        self.ref['poses'].reverse()
        segment, = inspect(self.path, reference=self.ref)['segments']
        self.assertAlmostEqual(segment['lift_work_J'], -2.1 * 9.81)
        self.assertAlmostEqual(segment['samples'][-1]['hold_Nm'], 2.1 * 9.81)

    def test_wheel_rate_changes_projected_inertia(self):
        self.ref['poses'][1]['q_deg']['w'] = 90
        segment, = inspect(self.path, reference=self.ref)['segments']
        self.assertAlmostEqual(segment['samples'][0]['effective_inertia_kg_m2'],
                               1 + .1**2 + .03 + 1.1**2 + .03)

    def test_repeated_hip(self):
        self.ref['poses'].append(self.ref['poses'][-1])
        with self.assertRaisesRegex(ValueError, 'nonzero hip'):
            inspect(self.path, reference=self.ref)

    def test_rejects_wrong_reference(self):
        self.ref['total_kg'] = 5
        with self.assertRaisesRegex(ValueError, 'gross mass'):
            inspect(self.path, reference=self.ref)

    def test_guided(self):
        report = inspect(self.path, guided=self.guide)
        self.assertEqual(report['status'], 'inspection only')
        segment, = report['segments']
        self.assertEqual(segment['radians_per_hip_rad'], dict(h=1, k=2, w=0))
        self.assertLess(max(report['peak_errors'].values()), 1e-11)

    def test_bad_chain_stays_blocked_but_explains_effect(self):
        self.write(self.urdf.replace('parent link="lower"', 'parent link="base"'))
        with patch('sys.argv', ['program', str(self.path), '--guided', *self.guide]):
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(), 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report['status'], 'blocked')
        self.assertEqual(report['segments'][0]['axle_rise_mm'], 0)
        self.assertAlmostEqual(report['hip_subtree_kg'], 2)

    def test_rejects_projection_disagreement(self):
        with patch('cad.assembly_dynamics.mj.mj_mulM', side_effect=lambda m, d, out, x: out.fill(0)):
            with self.assertRaisesRegex(ValueError, 'cross-check failed'):
                inspect(self.path, guided=self.guide)

    def test_bounds(self):
        self.write(self.urdf.replace('upper="2"', 'upper="0.5"'))
        with self.assertRaisesRegex(ValueError, 'outside exported limits'):
            inspect(self.path, guided=self.guide)

    def test_constant_wheel_angle_at_upper_limit(self):
        wheel = joint('w', 'lower', 'rim', 1)
        limited = wheel.replace('upper="2"', f'upper="{math.radians(12)}"')
        self.write(self.urdf.replace(wheel, limited))
        self.ref['sha256'] = inventory(self.path)[0]['sha256']
        for pose in self.ref['poses']:
            pose['q_deg']['w'] = 12
        report = inspect(self.path, reference=self.ref)
        self.assertEqual(report['status'], 'inspection only')
        self.assertEqual(report['segments'][0]['radians_per_hip_rad']['w'], 0)

    def test_requires_distinct_named_joints(self):
        with self.assertRaisesRegex(ValueError, 'invalid guided joint map'):
            inspect(self.path, guided=['h', 'h', 'w'])


if __name__ == '__main__':
    unittest.main()
