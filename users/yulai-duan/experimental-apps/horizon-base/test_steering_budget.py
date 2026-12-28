"""python -B test_steering_budget.py tests the V4 steering diagnostic.

Unittest results for simulated seconds, rad/s, wheel speeds in m/s and
invalid windows. No physical measurements or drive access.
"""
import math
import unittest

from steering_budget import END, START, budget, compile_host, geometry, trace


class SteeringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()
        cls.dim = geometry()
        cls.left = trace(cls.lib, .0005, 1)

    def test_mirrored_turns_and_signed_losses(self):
        track, length = self.dim
        self.assertAlmostEqual(track, .638)
        self.assertAlmostEqual(length, .6985)
        for sign, rows in ((1, self.left), (-1, trace(self.lib, .0005, -1))):
            w = budget(rows, *self.dim)['window']
            self.assertAlmostEqual(w['delivered_fraction'], .06745, delta=.0001)
            self.assertAlmostEqual(w['yaw_fraction_of_delivered'], .4533, delta=.001)
            self.assertAlmostEqual(w['actual_rad_s']*sign, .01223, delta=.0001)
            self.assertAlmostEqual(w['requested_min_peak_lateral_m_s'], .1397)
            self.assertAlmostEqual(w['overall_fraction'],
                                   w['delivered_fraction']*w['yaw_fraction_of_delivered'])
            self.assertAlmostEqual(w['desired_rad_s'] - w['actual_rad_s'],
                                   w['mixer_gap_rad_s'] + w['speed_gap_rad_s'] + w['yaw_gap_rad_s'])

    def test_straight_and_zero_delivery_do_not_divide_by_noise(self):
        straight = budget(trace(self.lib, .0005, 0), *self.dim)['window']
        for key in ('delivered_fraction', 'yaw_fraction_of_delivered', 'overall_fraction'):
            self.assertIsNone(straight[key])
        self.assertAlmostEqual(straight['actual_rad_s'], 0.)
        stopped = [{k: 0. if k.startswith('obs_m_s_') else v for k, v in row.items()}
                   for row in self.left]
        w = budget(stopped, *self.dim)['window']
        self.assertEqual(w['delivered_fraction'], 0.)
        self.assertIsNone(w['yaw_fraction_of_delivered'])

    def test_heading_wrap_and_endpoints(self):
        rows = list(self.left)
        for i in range(START, END+1):
            angle = math.pi - .1 + .2*(i-START)/(END-START)
            rows[i] = dict(rows[i], yaw_rad=math.remainder(angle, 2*math.pi))
        self.assertAlmostEqual(budget(rows, *self.dim)['window']['actual_rad_s'], .2)
        rows[END]['valid'] = 0
        self.assertIsNone(budget(rows, *self.dim)['window'])

    def test_interrupted_or_incomplete_data_no_score(self):
        gated = budget(trace(self.lib, .001, 1), *self.dim)
        self.assertIsNone(gated['window'])
        self.assertEqual(gated['reason'], 'support')
        with self.assertRaises(ValueError):
            budget(self.left[:START] + self.left[START+1:], *self.dim)
        with self.assertRaises(ValueError):
            budget(self.left, 0., .7)


if __name__ == '__main__':
    unittest.main()
