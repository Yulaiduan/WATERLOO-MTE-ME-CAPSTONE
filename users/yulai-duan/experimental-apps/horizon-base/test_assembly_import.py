"""python -B -m unittest test_assembly_import checks the single-corner preflight.

Uses synthetic URDF ZIPs, SI inertias, mm coordinates and angles in degrees.
The analytical two-link example is unrelated to the physical robot.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from cad.assembly_import import inventory, main, preflight, template


def link(name):
    # A quarter turn about Z exchanges the first two principal moments.
    return f"""<link name="{name}"><inertial>
        <mass value="1"/><origin xyz="0 0.1 0" rpy="0 0 1.5707963267948966"/>
        <inertia ixx="0.02" iyy="0.03" izz="0.04" ixy="0" ixz="0" iyz="0"/>
        </inertial></link>"""


def joint(name, parent, child, length):
    return f"""<joint name="{name}" type="revolute">
        <parent link="{parent}"/><child link="{child}"/>
        <origin xyz="0 {length} 0" rpy="0 0 0"/><axis xyz="1 0 0"/>
        <limit lower="-2" upper="2" effort="10" velocity="10"/></joint>"""


class AssemblyImport(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name) / 'single.zip'
        self.links = ('base', 'upper', 'lower', 'rim')
        self.urdf = ('<robot name="test">' + ''.join(map(link, self.links))
                     + joint('h', 'base', 'upper', 0) + joint('k', 'upper', 'lower', 1)
                     + joint('w', 'lower', 'rim', 1) + '</robot>')
        self.write(self.urdf)
        self.ref = dict(
            sha256=inventory(self.path)[0]['sha256'], revision='test', configuration='one wheel',
            root_frame='base xyz', reference_source='analytical', hip='h', knee='k', wheel='w',
            tolerance=dict(mass_kg=1e-5, com_m=1e-6, inertia_kg_m2=1e-7, point_mm=.1, axis=1e-5),
            total_kg=4, links={l: dict(instances_kg={l: 1}, com_m=[0, .1, 0],
                                      inertia_kg_m2=[.03, .02, .04, 0, 0, 0])
                               for l in self.links},
            poses=[dict(q_deg=dict(h=0, k=0, w=0), hip_mm=[0, 0, 0], knee_mm=[0, 1000, 0],
                        axle_mm=[0, 2000, 0], wheel_axis=[1, 0, 0]),
                   dict(q_deg=dict(h=90, k=-90, w=0), hip_mm=[0, 0, 0], knee_mm=[0, 0, 1000],
                        axle_mm=[0, 1000, 1000], wheel_axis=[1, 0, 0])])

    def write(self, text):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('part.urdf', text)

    def blocked(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            preflight(self.path, self.ref)

    def test_signed_sweep_and_rotated_inertia(self):
        result = preflight(self.path, self.ref)
        self.assertEqual(result['status'], 'consistent')
        self.assertEqual(result['occurrences'], 4)
        self.assertLess(result['max_point_error_mm'], 1e-9)
        self.assertAlmostEqual(result['axle_from_hip_mm'][1][2], 1000.)

    def test_template_is_not_a_reference(self):
        summary, _, moving = inventory(self.path)
        self.ref = template(summary, moving)
        self.assertIsNone(self.ref['total_kg'])
        self.blocked('revision')

    def test_archive_replaced(self):
        self.write(self.urdf.replace('name="test"', 'name="other"'))
        self.blocked('digest mismatch')

    def test_mass_shift_with_equal_total(self):
        self.ref['links']['upper']['instances_kg']['upper'] = .75
        self.ref['links']['lower']['instances_kg']['lower'] = 1.25
        self.blocked('mass mismatch')

    def test_duplicate_occurrence(self):
        self.ref['links']['lower']['instances_kg'] = {'upper': 1}
        self.blocked('duplicate')

    def test_missing_occurrence(self):
        self.ref['links']['base']['instances_kg'].clear()
        self.blocked('missing BOM')

    def test_missing_link(self):
        del self.ref['links']['lower']
        self.blocked('link set mismatch')

    def test_extra_mass(self):
        self.ref['total_kg'] = 5
        self.blocked('gross mass')

    def test_missing_inertial(self):
        self.write(self.urdf.replace(link('upper'), '<link name="upper"/>'))
        self.blocked('upper: need exactly one inertial')

    def test_missing_axis(self):
        self.write(self.urdf.replace('<axis xyz="1 0 0"/>', ''))
        self.blocked('missing signed axis')

    def test_missing_limit(self):
        self.write(self.urdf.replace('<limit lower="-2" upper="2" effort="10" velocity="10"/>', ''))
        self.blocked('missing revolute limits')

    def test_impossible_tensor(self):
        self.write(self.urdf.replace('izz="0.04"', 'izz="0.07"'))
        self.blocked('principal moments')

    def test_wrong_com(self):
        self.ref['links']['base']['com_m'][0] = .005
        self.blocked('center of mass')

    def test_wrong_tensor_sign(self):
        self.ref['links']['lower']['inertia_kg_m2'][3] = -.0001
        self.blocked('inertia mismatch')

    def test_wheel_branch_fixed_to_root(self):
        self.write(self.urdf.replace('parent link="lower"', 'parent link="base"'))
        self.ref['sha256'] = inventory(self.path)[0]['sha256']
        self.blocked('w must descend from k')

    def test_reversed_height(self):
        self.ref['poses'][1]['axle_mm'][2] *= -1
        self.blocked('joint position mismatch')

    def test_reversed_axis(self):
        self.ref['poses'][1]['wheel_axis'][0] = -1
        self.blocked('signed wheel axis')

    def test_no_motion(self):
        self.ref['poses'][1] = self.ref['poses'][0]
        self.blocked('no h sweep')

    def test_unresolved_motion(self):
        self.ref['tolerance']['point_mm'] = 1000
        self.blocked('motion unresolved')

    def test_limit(self):
        self.ref['poses'][1]['q_deg']['h'] = 180
        self.blocked('outside exported limits')

    def test_missing_joint_position(self):
        del self.ref['poses'][1]['q_deg']['w']
        self.blocked('missing or extra')

    def test_nonfinite(self):
        self.ref['tolerance']['com_m'] = float('nan')
        self.blocked('invalid com_m')

    def cli(self, *args):
        with patch('sys.argv', ['program', str(self.path), *args]):
            with redirect_stdout(StringIO()) as output:
                code = main()
            return code, json.loads(output.getvalue())

    def test_inspection_never_claims_consistency(self):
        code, report = self.cli('--chain', 'h', 'k', 'w')
        self.assertEqual((code, report['status']), (0, 'inspection only'))
        self.assertFalse(report['blockers'])
        code, report = self.cli('--chain', 'h', 'w', 'k')
        self.assertEqual((code, report['status']), (1, 'blocked'))
        self.assertIn('descend', report['blockers'][0])

    def test_cli_reference(self):
        path = self.path.with_suffix('.json')
        path.write_text(json.dumps(self.ref), encoding='utf-8')
        code, report = self.cli('--reference', str(path))
        self.assertEqual((code, report['status']), (0, 'consistent'))

    def test_duplicate_key_cli(self):
        path = self.path.with_suffix('.json')
        path.write_text('{"link": 1, "link": 1}', encoding='utf-8')
        code, report = self.cli('--reference', str(path))
        self.assertEqual(code, 1)
        self.assertIn('duplicate key', report['reason'])


if __name__ == '__main__':
    unittest.main()
