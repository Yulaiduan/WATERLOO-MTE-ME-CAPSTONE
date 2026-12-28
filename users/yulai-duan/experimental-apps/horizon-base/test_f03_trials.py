"""Run python -B -m unittest test_f03_trials with synthetic inertial data.

Exercise SI mass accounting, folded-angle mapping, support and rejection of
incompatible groups. No claim of hardware or physical joint-limit validity.
"""
import unittest
from unittest.mock import patch

import mujoco as mj
import numpy as np

from cad.assembly_trials import HIP_GROUP
from cad.f03_trials import (D, H, E, K, W, ContactProbe, FourCorner, Profile, Trial, corner_data,
                            contact_plant, events, report, standing)
from sim.plant import LINK, NAMES, NEUTRAL


def groups():
    return {j: (1., np.array([.01, y, .02]), np.diag([.03, .02, .04]))
            for j, y in zip(('fixed', D, H, E, K, W), [0., 0., LINK/2, LINK, LINK/2, 0.])}


def data(mode):
    with patch('cad.f03_trials.folded', return_value=(groups(), 'synthetic')):
        return corner_data(None, mode)


def fixture(mode='cad', **kw):
    return FourCorner(data(mode), Trial(force_N=0.), Profile(delay_ms=0, force_N=0.), **kw)


class F03Trials(unittest.TestCase):
    def test_refine_probe_preserves_timing_and_slew(self):
        baseline = contact_plant(data('belt'), 150., .0005)
        for step in (.00025, .000125):
            sim = contact_plant(data('belt'), 150., step)
            self.assertAlmostEqual(sim.m.opt.timestep*sim.substeps, .005)
            self.assertAlmostEqual(sim.dt*len(sim.delayed), .002)
            np.testing.assert_allclose(sim.slew/sim.dt, baseline.slew/baseline.dt)
        with self.assertRaises(ValueError):
            contact_plant(data('belt'), 150., .0003)

    def test_reject_unknown_mode_and_partial_groups(self):
        with self.assertRaises(ValueError):
            data('unknown')
        partial = groups()
        del partial[W]
        with patch('cad.f03_trials.folded', return_value=(partial, 'synthetic')):
            with self.assertRaises(ValueError):
                corner_data(None, 'cad')

    def test_heights_and_shaft_directions(self):
        for mode in ('cad', 'belt'):
            sim = fixture(mode)
            m, d = sim.m, sim.d
            for h, drive in np.deg2rad([[30., 0.], [25., 0.], [30., 10.]]):
                shaft = -.5*drive if mode == 'cad' else .5*(drive-h)
                output = -2*shaft/3 if mode == 'cad' else 2*(shaft+2*h)/3
                for n in NAMES:
                    for suffix, value in [('input', drive), ('hip', np.pi-h),
                                          ('shaft', shaft), ('knee', 2*h-np.pi),
                                          ('spin', -output)]:
                        d.joint(n+'_'+suffix).qpos[0] = value
                mj.mj_forward(m, d)
                self.assertEqual(d.ne, 12)
                np.testing.assert_allclose(d.efc_pos[:12], 0., atol=1e-10)
                for n in NAMES:
                    delta = d.body(n+'_wheel').xpos - d.body(n+'_upper').xpos
                    self.assertAlmostEqual(delta[2], -2*LINK*np.sin(h))

    def test_veto_retained_without_scores(self):
        with patch('cad.f03_trials.run', return_value=(
                dict(host=3., veto=dict(tick=250, reason='support'), holds=[]), [])):
            stats, _ = standing(None, data('cad'), .001, 400.)
        self.assertEqual(stats['veto']['reason'], 'support')
        self.assertFalse(stats['holds'])
        self.assertNotIn('host', stats)

    def test_missing_assist_bracket_preserves_runs(self):
        result = dict(holds=[dict(target_mm=0., z_from_reset_mm=-2.)],
                      force_N=0., assist_Nm=0., step_ms=1., hip_reserve=True, veto=None)
        with patch('cad.f03_trials.folded', return_value=(groups(), 'synthetic')), \
             patch('cad.f03_trials.compile_host'), patch('cad.f03_trials.unloading'), \
             patch('cad.f03_trials.standing', return_value=(result, [])):
            output = report(None, 'cad')
        self.assertEqual(len(output['height']), 8)
        self.assertEqual(len(output['unloading']), 12)
        self.assertFalse(output['sensitivity']['checks'])
        self.assertIn('blocked', output['sensitivity'])

    def test_folded_travel_includes_each_corner_and_reset(self):
        sim = fixture()
        np.testing.assert_allclose(list(sim.travel().values()), [[30., 30.], [60., 60.]])
        sim.d.joint('RL_hip').qpos[0] = np.radians(153.)
        sim.d.joint('RL_knee').qpos[0] = np.radians(-126.)
        sim.d.joint('FR_hip').qpos[0] = np.radians(147.)
        sim.d.joint('FR_knee').qpos[0] = np.radians(-114.)
        sim._measure_gears()
        np.testing.assert_allclose(list(sim.travel().values()), [[27., 33.], [54., 66.]])
        sim.reset()
        np.testing.assert_allclose(list(sim.travel().values()), [[30., 30.], [60., 60.]])

    def test_moving_groups_and_wheel_budget(self):
        sim = fixture()
        lighter = fixture(keep_hip=False)
        self.assertAlmostEqual(lighter.m.body_mass.sum(), 39.25+4*(5.+2.7))
        self.assertAlmostEqual(sim.m.body_mass.sum(), 39.25+4*(HIP_GROUP+3.+2.7))
        for n in NAMES:
            side = -1 if n[1] == 'L' else 1
            self.assertAlmostEqual(sim.m.body(n+'_upper').ipos[0], side*.01)
            self.assertAlmostEqual(sim.m.body(n+'_output').mass[0]+sim.m.body(n+'_wheel').mass[0], 2.7)
        for _ in range(60):
            sim.step(NEUTRAL)
        self.assertGreater(min(sim.contacts()[0]), 1.)
        self.assertLess(sim.peak_residual, .001)

    def test_distinguish_between_read_gaps_from_visible_events(self):
        loads = np.full((21, 4), 150.)
        loads[1:3, 3] = 0.
        loads[9:11, 1] = 1.
        loads[20, 2] = 0.
        result = events(loads, 10)
        self.assertEqual([r['observed_in_loop'] for r in result], [False, True, True])
        self.assertEqual([r['steps'] for r in result], [2, 2, 1])
        self.assertEqual([r['start_ms'] for r in result], [240.5, 244.5, 250.])
        self.assertEqual([r['wheel'] for r in result], ['RR', 'FR', 'RL'])

    def test_probing_preserves_trajectory_and_timing(self):
        trial = Trial(physics_s=.0005, force_N=0.)
        profile = Profile(force_N=0., delay_ms=0)
        probe = ContactProbe(data('cad'), trial, profile)
        ref = FourCorner(data('cad'), trial, profile)
        for _ in range(52):
            probe.step(NEUTRAL)
            ref.step(NEUTRAL)
        np.testing.assert_array_equal(probe.d.qpos, ref.d.qpos)
        np.testing.assert_array_equal(probe.d.qvel, ref.d.qvel)
        self.assertEqual(len(probe.samples_N), 4*probe.substeps)
