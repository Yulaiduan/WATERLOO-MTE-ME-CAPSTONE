"""Run python -m unittest -v test_viewer from the IMU bench.

Use synthetic 115200-baud protocol lines with signed Q14 components. Assert
orientation, sample counts, freshness in seconds and Hz. No hardware exercised.
"""
import unittest
from unittest.mock import patch

import viewer


class Frames(unittest.TestCase):
    def setUp(self):
        viewer.times.clear()
        viewer.remote_times.clear()
        viewer.state.update(jumps=0, remote_hz=0, remote_max_gap_ms=0)
        viewer.state.update(q=None, quality=None, samples=0, seq=None, status="Waiting")

    def test_serial_clock(self):
        viewer.ingest("@1000000000 Q,254,0,0,0,16384,3")
        viewer.ingest("@1005000000 Q,255,0,0,0,16384,3")
        viewer.ingest("@1010000000 Q,0,0,0,0,16384,3")
        self.assertEqual(viewer.snapshot()["remote_hz"], 200)
        self.assertEqual(viewer.snapshot()["remote_max_gap_ms"], 5)
        self.assertEqual(viewer.snapshot()["jumps"], 0)
        viewer.ingest("@1020000000 Q,2,0,0,0,16384,3")
        self.assertEqual(viewer.snapshot()["jumps"], 1)

    def test_invalid(self):
        for line in ["", "Q,0,0,0,0,0,0", "Q,1,0,0,0,16384,4", "Q,256,0,0,0,16384,1",
                     "Q,-1,0,0,0,16384,1", "Q,0,nan,0,0,0,0", "Q,0,0,0,0,16384",
                     "Q,20,0,0,0,30000,1", "Q,0,0,0,0,16384,1,2", "random"]:
            viewer.ingest(line)
        self.assertEqual(viewer.snapshot()["samples"], 0)
        self.assertIsNone(viewer.snapshot()["q"])

    def test_sign_and_status(self):
        viewer.ingest("Q,255,0,0,-11585,11585,2\r\n")
        data = viewer.snapshot()
        self.assertAlmostEqual(data["q"][2], -(0.5 ** .5))
        self.assertEqual(data["quality"], 2)
        viewer.ingest("# waiting for INT")
        self.assertEqual(viewer.snapshot()["status"], "waiting for INT")
        self.assertEqual(viewer.snapshot()["samples"], 1)

    @patch("viewer.time.monotonic")
    def test_pause_and_resume(self, now):
        now.return_value = 2
        viewer.ingest("Q,255,0,0,0,16384,3")
        now.return_value = 2.02
        viewer.ingest("Q,0,0,0,0,16384,3")
        self.assertEqual(viewer.snapshot()["hz"], 50)
        now.return_value = 3
        self.assertEqual(viewer.snapshot()["hz"], 0)
        self.assertIn("paused", viewer.snapshot()["status"])
        viewer.ingest("Q,1,0,0,0,16384,3")
        self.assertEqual(viewer.snapshot()["hz"], 0)
        self.assertEqual(viewer.snapshot()["samples"], 3)
