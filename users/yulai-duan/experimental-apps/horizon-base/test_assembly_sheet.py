"""Run python -B -m unittest test_assembly_sheet for CAD worksheet checks.

An analytical four-link ZIP and signed degree, mm and SI evidence exercise
CSV to JSON to dynamics. No robot measurements or device access.
"""
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from cad.assembly_dynamics import inspect
from cad.assembly_import import preflight
from cad.assembly_sheet import HEADER, main
from test_assembly_import import joint, link


class Sheet(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name)
        self.archive, self.csv, self.ref = root/'rig.zip', root/'rig.csv', root/'rig.json'
        self.source = ('<robot name="test">' + ''.join(map(link, ['base', 'upper', 'lower', 'rim']))
                       + joint('h', 'base', 'upper', 0) + joint('k', 'upper', 'lower', 1)
                       + joint('w', 'lower', 'rim', 1) + '</robot>')
        self.write_archive(self.source)
        self.run_cli('--new', self.csv)
        with self.csv.open(newline='') as f:
            header, *self.rows = csv.reader(f)
        self.assertEqual(tuple(header), HEADER)
        # Four links of 1 kg, the upper link has two separate occurrences.
        for row in self.rows:
            section, item, field, unit, value, uid = row
            if section == 'archive':
                continue
            self.assertEqual((value, uid), ('', ''))
            if section == 'report':
                row[4] = dict(source='calculation, '+item, revision='R1', configuration='rig',
                              root_frame='base xyz', total='4')[field]
            elif section == 'tolerance':
                row[4] = '1e-6'
            elif section == 'bom':
                row[4:] = ['0.25' if item == 'upper' else '1', item+'-01']
            elif section == 'link':
                row[4] = dict(com_y='0.1', inertia_xx='0.03', inertia_yy='0.02',
                              inertia_zz='0.04').get(field, '0')
            elif section == 'angle':
                row[4] = '0' if item == 'P1' else dict(h='90', k='-90', w='0')[field]
            else:
                y, z = ('1000', '0') if item == 'P1' else ('0', '1000')
                row[4] = dict(knee_mm_y=y, knee_mm_z=z, axle_mm_y=str(int(y)+1000),
                              axle_mm_z=z, wheel_axis_x='1').get(field, '0')
        self.rows.append(['bom', 'upper', 'mass', 'kg', '0.75', 'upper-02'])

    def write_archive(self, xml):
        with ZipFile(self.archive, 'w') as out:
            out.writestr('leg.urdf', xml)

    def run_cli(self, *args, code=0):
        argv = ['sheet', str(self.archive), '--revision', 'R1', '--configuration', 'rig',
                '--chain', 'h', 'k', 'w', *map(str, args)]
        with patch('sys.argv', argv), redirect_stdout(StringIO()) as output:
            status = main()
        self.assertEqual(status, code, output.getvalue())
        return json.loads(output.getvalue())

    def check(self, error=None):
        with self.csv.open('w', encoding='utf-8-sig', newline='') as f:
            csv.writer(f).writerows([HEADER, *self.rows])
        report = self.run_cli('--check', self.csv, '--save-reference', self.ref, code=int(bool(error)))
        if error:
            self.assertIn(error, report['reason'])
            self.assertFalse(self.ref.exists())
        return report

    def test_round_trip_including_reordered_rows(self):
        self.rows.reverse()
        self.assertEqual(self.check()['status'], 'inspection only')
        ref = json.loads(self.ref.read_text())
        self.assertEqual(preflight(self.archive, ref)['occurrences'], 5)
        self.assertEqual(ref['poses'][1]['q_deg']['k'], -90)
        segment, = inspect(self.archive, reference=ref)['segments']
        self.assertAlmostEqual(segment['axle_rise_mm'], 1000.)
        self.assertAlmostEqual(segment['lift_work_J'], 2.1 * 9.81)

    def test_blank_and_overwrite(self):
        empty = self.csv.read_bytes()
        report = self.run_cli('--check', self.csv, '--save-reference', self.ref, code=1)
        self.assertIn('blank cells', report['reason'])
        self.assertFalse(self.ref.exists())
        self.run_cli('--new', self.csv, code=1)
        self.assertEqual(self.csv.read_bytes(), empty)

    def test_block_bad_topology_before_collection(self):
        self.write_archive(self.source.replace('parent link="lower"', 'parent link="base"'))
        path = self.csv.with_name('bad.csv')
        self.assertIn('must descend', self.run_cli('--new', path, code=1)['reason'])
        self.assertFalse(path.exists())

    def test_replaced_archive(self):
        self.write_archive(self.source.replace('"test"', '"other"'))
        self.check('sha256 mismatch')

    def test_report_identity(self):
        for item, field in [('mass', 'revision'), ('poses', 'configuration')]:
            row = next(r for r in self.rows if r[:3] == ['report', item, field])
            old, row[4] = row[4], 'other'
            self.check(f'{item} {field} mismatch')
            row[4] = old

    def test_duplicate_occurrence(self):
        self.rows[-1][5] = 'rim-01'
        self.check('duplicate occurrence')

    def test_duplicate_and_missing_scalar(self):
        self.rows.append(self.rows[1])
        self.check('duplicate field')
        self.rows.pop()
        del self.rows[1]
        self.check('incomplete row')

    def test_units_and_finite_values(self):
        self.rows[-1][3] = 'g'
        self.check('wrong unit')
        self.rows[-1][3:5] = ['kg', 'NaN']
        self.check('invalid mass')

    def test_reversed_axis(self):
        next(r for r in self.rows if r[2] == 'wheel_axis_x')[4] = '-1'
        self.check('signed wheel axis mismatch')

    def test_shifted_mass_with_same_total(self):
        self.rows[-1][4] = '0.7'
        next(r for r in self.rows if r[:2] == ['bom', 'lower'])[4] = '1.05'
        self.check('mass mismatch')


if __name__ == '__main__':
    unittest.main()
