"""Run python -B -m unittest test_f03 to check SI inertia and shaft kinematics.
Synthetic bodies exercise the reduction and reject unknown revisions. A
passing test does not qualify a physical assembly, motor or joint limit.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np

from cad.assembly_trials import D, H, E, K, W
from cad.f03 import (BEARINGS, LOCATIONS, bearing_delta, combine, normalized,
                     source, sweeps)
from cad.f03_trials import COEFFICIENTS


def fixture():
    # Six isotropic bodies. Intermediate and knee masses at the knee.
    return {j: (1., np.array([0., .2963 if j in (E, K) else 0., 0.]), .002*np.eye(3))
            for j in ('fixed', D, H, E, K, W)}


class TestF03(unittest.TestCase):
    def test_parallel_axis(self):
        rows = [(1., s*np.array([1., 2., 0.]), np.eye(3)) for s in (-1, 1)]
        mass, center, tensor = combine(iter(rows))
        self.assertEqual(mass, 2.)
        np.testing.assert_allclose(center, 0.)
        np.testing.assert_allclose(tensor, [[10., -4., 0.], [-4., 4., 0.], [0., 0., 12.]])

    def test_bearing_moments_and_mass(self):
        self.assertEqual(len(LOCATIONS), 10)
        total = 0.
        for sku, x, y, _ in LOCATIONS:
            c = np.array([x, y, 0.])*.001
            m, it, ia, grams, transverse, axial = BEARINGS[sku]
            kg, got, tensor = combine([(m, c, np.diag([it, ia, it])), bearing_delta(sku, c)])
            np.testing.assert_allclose(got, c)
            self.assertAlmostEqual(kg, grams/1000)
            want = np.diag([transverse, axial, transverse])*1e-9
            np.testing.assert_allclose(tensor, want, atol=1e-16)
            total += kg
        self.assertAlmostEqual(total, .501)

    def test_guard_revision(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test.zip'
            with ZipFile(path, 'w') as archive:
                archive.writestr('test.urdf', '<robot/>')
            with self.assertRaisesRegex(ValueError, 'inspected F03'):
                source(path)

    def test_invalid_group(self):
        with self.assertRaises(ValueError):
            normalized({H: fixture()[H]})
        with self.assertRaises(ValueError):
            combine([(1., np.array([0., np.nan, 0.]), np.eye(3))])
        with self.assertRaises(ValueError):
            combine([(1., np.zeros(3), np.diag([1., 1., 3.]))])

    def test_analytic_lift_and_transfer(self):
        h = np.deg2rad(27.5)
        L = .2963
        rise = 2*L*(np.sin(np.deg2rad(30))-np.sin(np.deg2rad(25)))
        for mode, result in sweeps(fixture()).items():
            with self.subTest(mode=mode):
                row = result['lift'][5]
                np.testing.assert_allclose(result['axle_delta_mm'], [0, 0, 1000*rise], atol=1e-9)
                self.assertAlmostEqual(result['spin_axle_drift_mm'], 0.)
                self.assertAlmostEqual(result['lift_work_J'], 2*9.81*rise)
                self.assertAlmostEqual(row['hold_Nm'][0], -4*9.81*L*np.cos(h))
                # Two translating knee masses, one wheel, and link/shaft spin.
                spin = 2.25 if mode == 'belt' else 4.
                expected = 2*L**2+(2*L*np.cos(h))**2+.002*spin
                self.assertAlmostEqual(row['inertia_kg_m2'][0][0], expected)
                np.testing.assert_allclose(row['wheel_spin_per_input'],
                                           [0. if mode == 'belt' else -1., 1/3])
                p = dict(zip(result['joints'], result['basis']))
                observed = np.array([p[D], p[E]]) @ np.linalg.inv([p[H], p[W]])
                np.testing.assert_allclose(observed, COEFFICIENTS[mode], atol=1e-10)
