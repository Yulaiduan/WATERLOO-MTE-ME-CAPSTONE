"""Run python -m unittest test_drift. Check slope, wrap and gap handling.

Inputs are synthetic angles in degrees and time in seconds. Unit checks only.
No sensor accuracy, transport reliability or absolute heading is inferred.
"""
import math
import unittest
import drift


class DriftTests(unittest.TestCase):
    def test_wrap(self):
        data = drift.fit([0, 60, 120], [179, -180, -179])
        self.assertEqual(data["deg_min"], 1)
        self.assertEqual(data["rms_deg"], 0)

    def test_known_rate(self):
        obs = [dict(poll=t, samples=t*200, seq=t*200%256, demo=False, quality=3, age=.002,
                    q=[0,0,math.sin(t*math.pi/7200),math.cos(t*math.pi/7200)]) for t in range(121)]
        data = drift.analyze(obs)
        self.assertEqual(data["yaw"]["deg_min"], 3)
        self.assertEqual(data["hz"], 200)
        self.assertEqual(data["seq_discontinuities"], 0)
        obs[60]["seq"] += 1
        self.assertIn("review", drift.analyze(obs))

    def test_demo_excluded(self):
        with self.assertRaises(ValueError):
            drift.analyze([{"demo":True}]*2)
