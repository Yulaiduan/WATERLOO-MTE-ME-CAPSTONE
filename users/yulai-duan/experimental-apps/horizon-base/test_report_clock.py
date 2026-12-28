"""python -B test_report_clock.py checks read-triggered IMU-only eligibility in us.
Counts C veto reasons. No simulated encoders or physical I/O.
"""
import unittest
from report_clock import screen, fixture


class ReportClockTests(unittest.TestCase):
    def test_imu_alone_never_sufficient(self):
        row = screen(fixture(600))
        self.assertEqual(row['reasons'], {'imu':1, 'encoder':599})
        self.assertEqual(row['valid_requests'], 0)

    def test_gap_and_bad_data(self):
        reports = fixture(12)
        reports['end'][4:] += 5000
        reports['packet'][8] += 1
        reports['q14'][10] = 0
        row = screen(reports)
        self.assertEqual(row['reasons']['cycle'], 1)
        self.assertGreater(row['reasons']['imu'], 1)
        self.assertGreater(row['stream_faults'], 0)
        self.assertEqual(row['valid_requests'], 0)

    def test_malformed_units(self):
        reports = fixture(4)
        reports['g10'][1,1] = 65536
        with self.assertRaises(ValueError):
            screen(reports)


if __name__ == '__main__':
    unittest.main()
