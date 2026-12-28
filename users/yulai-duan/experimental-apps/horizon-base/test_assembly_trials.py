"""Run python -B -m unittest test_assembly_trials on a synthetic six-link ZIP.

Checks SI inertial transfer, contact, controller reset and both gear models
without commercial CAD files, hardware access or validation of physical masses.
"""
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import mujoco as mj
import numpy as np

from cad.assembly_trials import (D, H, E, K, W, FourCorner, Trial, Profile,
                                 corner_data, fit_assist, HIP_GROUP)
from sim.plant import LINK, NAMES, NEUTRAL, REF, RIDE
from test_assembly_import import joint, link


class AssemblyTrials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'test.zip'
        nodes = ['base', 'input', 'upper', 'shaft', 'lower', 'output']
        self.links = ''.join(link(x).replace('xyz="0 0.1 0"', 'xyz="0.01 0.05 0"') for x in nodes)
        self.joints = (joint(D, 'base', 'input', 0) + joint(H, 'base', 'upper', 0)
                       + joint(E, 'upper', 'shaft', LINK) + joint(K, 'upper', 'lower', LINK)
                       + joint(W, 'lower', 'output', -LINK)).replace(
                           'axis xyz="1', 'axis xyz="-1')
        self.joints = self.joints.replace(
            joint(K, 'upper', 'lower', LINK).replace('axis xyz="1', 'axis xyz="-1'),
            joint(K, 'upper', 'lower', LINK))
        self.write(self.joints)

    def write(self, joints):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('test.urdf', '<robot name="test">'+self.links+joints+'</robot>')

    def plant(self, mode='cad', keep=True):
        return FourCorner(corner_data(self.path, mode), Trial(force_N=0.),
                          Profile(force_N=0., delay_ms=0), keep_hip=keep)

    def test_no_double_counting(self):
        a, b = self.plant(), self.plant(keep=False)
        self.assertAlmostEqual(a.m.body_mass.sum(), 39.25+4*(HIP_GROUP+3+2.7))
        self.assertAlmostEqual(b.m.body_mass.sum(), 39.25+4*(2+3+2.7))
        for n in NAMES:
            self.assertAlmostEqual(a.m.body(n+'_output').mass[0]+a.m.body(n+'_wheel').mass[0], 2.7)

    def test_reversible_mapping_and_vertical_motion(self):
        for mode in ('cad', 'belt'):
            sim = self.plant(mode)
            m, d = sim.m, sim.d
            for hip, drive in ((30., -10.), (25., 20.)):
                h, u = np.radians([hip, drive])
                v = -2*u if mode == 'cad' else .5*(u-h)
                w = 4*u/3 if mode == 'cad' else u/3+h
                for n in NAMES:
                    for key, angle in [('input', u), ('hip', np.pi-h), ('shaft', v),
                                       ('knee', 2*h-np.pi), ('spin', -w)]:
                        d.joint(n+'_'+key).qpos[0] = angle
                mj.mj_forward(m, d)
                self.assertEqual(d.ne, 12)
                np.testing.assert_allclose(d.efc_pos[:12], 0., atol=1e-10)
                for n in NAMES:
                    delta = d.body(n+'_wheel').xpos - d.body(n+'_upper').xpos
                    self.assertAlmostEqual(delta[2], -2*LINK*np.sin(h))
                    self.assertAlmostEqual(delta[0], 0.)
                    self.assertAlmostEqual(abs(delta[1]), .120918)

    def test_mirrored_center_and_orientation(self):
        sim = self.plant()
        for n in NAMES:
            side = -1 if n[1] == 'L' else 1
            self.assertAlmostEqual(sim.m.body(n+'_upper').ipos[0], side*.01)
            self.assertAlmostEqual(sim.m.body(n+'_upper').ipos[1], -.05)
            self.assertAlmostEqual(sim.m.body(n+'_lower').ipos[1], .05)

    def test_supported_reset(self):
        for mode in ('cad', 'belt'):
            sim = self.plant(mode)
            initial = sim.d.qpos.copy()
            for _ in range(50):
                sim.step(NEUTRAL)
            self.assertFalse(sim.contacts()[1])
            self.assertGreater(sim.contacts()[0].min(), 1.)
            self.assertLess(sim.peak_residual, .001)
            sim.reset()
            np.testing.assert_allclose(initial, sim.d.qpos)
            np.testing.assert_allclose(sim.d.qpos[sim.hq], RIDE)
            np.testing.assert_allclose(initial[:7], REF['qpos'][:7])

    def test_wrong_geometry_or_reparented_output_fails(self):
        for invalid in (self.joints.replace('0.2963', '0.3000'),
                        self.joints.replace('parent link="lower"', 'parent link="base"')):
            self.write(invalid)
            with self.assertRaises(ValueError):
                self.plant()

    def test_gear_measurement_uses_current_pose_even_before_forward(self):
        for mode in ('cad', 'belt'):
            sim = self.plant(mode)
            sim.d.joint('FR_shaft').qpos[0] += .002
            self.assertAlmostEqual(max(abs(sim.d.efc_pos[:12])), 0.)
            sim._measure_gears()
            self.assertAlmostEqual(sim.peak_residual, .002)
            mj.mj_forward(sim.m, sim.d)
            self.assertAlmostEqual(sim.peak_residual, max(abs(sim.d.efc_pos[:12])))

    def test_no_preload_extrapolation_or_veto(self):
        low = dict(holds=[dict(target_mm=0, z_from_reset_mm=-3.)], step_ms=1.,
                   assist_Nm=0., force_N=0., hip_reserve=True, veto=None)
        high = dict(low, holds=[dict(target_mm=0, z_from_reset_mm=1.)], assist_Nm=4.)
        self.assertEqual(fit_assist(low, high), 3.)
        for changes in [dict(veto='support'), dict(step_ms=.5), dict(hip_reserve=False),
                        dict(force_N=150.), dict(holds=low['holds'])]:
            with self.assertRaises(ValueError):
                fit_assist(low, dict(high, **changes))
