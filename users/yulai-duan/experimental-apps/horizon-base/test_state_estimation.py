"""python -B test_state_estimation.py. Offline E1 SI frame, sign, age and linkage checks."""
import math
import unittest
import numpy as np
import mujoco as mj

from bridge import Loop, RIDE, compile_host, sample
from sim.plant import Plant
from state_estimation import aligned, axle_heights_m, from_xyzw


def packet():
    return sample(3, up=(0., 0., 1.), gyro=(.1, .2, .3), q=(RIDE,)*4, dq=(0.,)*4,
                  wheels=(0.,)*4, supported=True, valid=True, stamp=15000)


class EstimatorTests(unittest.TestCase):
    def test_lift_directions(self):
        loop = Loop(compile_host())
        h = math.radians(2)/2
        for x, y in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            q = np.array([x*math.sin(h), y*math.sin(h), 0., math.cos(h)])
            up, g = from_xyzw(q, np.zeros(3), np.eye(3))
            np.testing.assert_allclose(up, from_xyzw(-q, g, np.eye(3))[0])
            fl, fr, rl, rr = loop.shadow(up, g)
            # +sensor X tips front down, +sensor Y raises the right side.
            if x:
                self.assertLess((fl+fr-rl-rr)*x, 0.)
            else:
                self.assertGreater((fr+rr-fl-rl)*y, 0.)

    def test_known_mount_and_input_preserved(self):
        r = np.array([[0., -1, 0], [1, 0., 0], [0, 0, 1.]])
        raw = packet()
        raw.up[:] = (.6, 0., .8)
        out = aligned(raw, r)
        np.testing.assert_allclose(out.gyro, [-.2, .1, .3])
        np.testing.assert_allclose(out.up, [0., .6, .8])
        np.testing.assert_allclose(raw.up, [.6, 0., .8])
        np.testing.assert_allclose(from_xyzw([0., 0., 0., 1.], raw.gyro, r)[1], out.gyro)

    def test_bad_mount_and_quaternion(self):
        for r in [None, np.ones((3, 3)), np.diag([1., -1., 1.])]:
            with self.assertRaises(ValueError):
                aligned(packet(), r)
        for q in [[0]*4, [0, 0, math.nan, 1], [0, 0, 0, 16384]]:
            with self.assertRaises(ValueError):
                from_xyzw(q, [0]*3, np.eye(3))

    def test_unknown_support_and_missing_feedback(self):
        for value in [0, 2]:
            p = packet()
            p.supported = value
            self.assertFalse(aligned(p, np.eye(3)).supported)
        for field in ['imu_ok', 'encoders_ok', 'up', 'gyro', 'q', 'dq', 'wheels']:
            p = packet()
            if field.endswith('_ok'):
                setattr(p, field, 0)
            else:
                getattr(p, field)[0] = float('nan')
            out = aligned(p, np.eye(3))
            self.assertFalse(out.supported)
            self.assertIsNone(axle_heights_m(out))

    def test_wrapping_age(self):
        for field, limit in [('imu_time', 2000), ('encoder_time', 5000)]:
            for age in [-1, 0, limit, limit+1]:
                p = packet()
                p.now = p.imu_time = p.encoder_time = 10
                setattr(p, field, (10-age) & 0xffffffff)
                self.assertEqual(bool(aligned(p, np.eye(3)).supported), 0 <= age <= limit)

    def test_against_fixture_kinematics(self):
        s = Plant('stand')
        p = packet()
        q = np.deg2rad([142., 150., 152., 158.])
        s.d.qpos[s.hq], s.d.qpos[s.hq+1] = q, np.pi-2*q
        s.d.qpos[3:7] = np.array([.99, .1, -.04, .03])/np.linalg.norm([.99, .1, -.04, .03])
        mj.mj_forward(s.m, s.d)
        p.up[:], p.q[:] = s.d.xmat[s.base, 6:9], q
        truth = s.d.xpos[s.wheels, 2]-s.d.xpos[s.base, 2]
        np.testing.assert_allclose(axle_heights_m(aligned(p, np.eye(3))), truth, atol=1e-7)


if __name__ == '__main__':
    unittest.main()
