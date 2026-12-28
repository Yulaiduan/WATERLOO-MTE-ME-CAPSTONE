"""python -B test_load_probe.py validates SI load diagnostics on the V4 fixture only.
Covers gravity projection, contact labels, calibration errors and unchanged vetoes.
"""
import unittest

import mujoco as mj
import numpy as np

from bridge import compile_host
from load_probe import StaticLoads, run, score
from sim.plant import LINK, Plant


class TestLoads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_gravity_projection_and_torque_sign(self):
        s = Plant('stand')
        model = StaticLoads(s.m)
        q = np.deg2rad([132., 148., 151., 168.])
        s.d.qpos[s.hq], s.d.qpos[s.hq+1] = q, np.pi-2*q
        quat = np.array([.99, .1, .07, -.03])
        s.d.qpos[3:7] = quat/np.linalg.norm(quat)
        s.d.qvel[:] = 0
        mj.mj_forward(s.m, s.d)
        up = s.d.xmat[s.base, 6:9]
        bias = s.d.qfrc_bias
        # Static torque cancelling gravity and spring alone leaves no external load.
        torque = bias[s.h]-2*bias[s.k]+bias[s.w]-s.support(q)
        inputs = (q, np.zeros(4), np.zeros(4), up)
        np.testing.assert_allclose(model.estimate(*inputs, torque), 0., atol=1e-9)
        jac = -2*LINK*np.cos(q)*up[2]
        known = np.array([0., 50., 100., 200.])
        np.testing.assert_allclose(model.estimate(*inputs, torque-jac*known), known, atol=1e-9)

    def test_invalid_inputs(self):
        s = Plant('stand')
        model = StaticLoads(s.m)
        for index in range(5):
            fields = [s.obs.q, s.obs.dq, s.obs.wheel, s.obs.up, s.applied[:4]]
            fields[index] = fields[index].copy()
            fields[index][0] = np.nan
            with self.assertRaises(ValueError):
                model.estimate(*fields)

    def test_threshold_counts(self):
        test = score(np.array([[10., 0., 20., 1.]]), np.array([[1., 2., 20., 1.]]))
        self.assertEqual((test['missed_loss'], test['false_loss']), (1, 1))

    def test_static_accuracy_and_spring_bias(self):
        for dt in [.001, .0005]:
            stand = run(self.lib, 'stand', dt)
            self.assertLess(stand['nominal']['peak_error_N'], .01)
            self.assertAlmostEqual(stand['spring_plus_10pct']['mae_N'], 15.16, delta=.05)
            pulse = run(self.lib, 'pulse', dt)
            self.assertGreater(pulse['delay_5ms']['peak_error_N'], pulse['nominal']['peak_error_N'])

    def test_contact_losses_still_vetoed(self):
        for case, dt, tick in [('turn', .001, 92), ('turn', .0005, None),
                               ('strip', .001, 273), ('strip', .0005, 289)]:
            with self.subTest(case=case, dt=dt):
                report = run(self.lib, case, dt)
                self.assertEqual(report['fault'], None if tick is None else
                                 dict(reason='support', tick=tick))
                self.assertEqual(report['loss_samples'], int(tick is not None))
                self.assertEqual(report['nominal']['missed_loss'], report['loss_samples'])
                if tick is not None:
                    self.assertGreater(report['nominal']['estimates_on_loss_N'][0], 150.)


if __name__ == '__main__':
    unittest.main()
