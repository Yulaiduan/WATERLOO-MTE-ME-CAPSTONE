"""Run python -B -m unittest test_delivery_clock. Synthetic IMU read times
in µs check censored delivery counts, timeout and timing margins. No bus I/O.
"""
import unittest

from delivery_clock import Session, Publication, compare, fixture


class ClockTests(unittest.TestCase):
    def test_last_fresh_encoder_boundary_stops_the_session(self):
        # 5,173 µs interval. Previous poll at read + 2 ms gives 3,173 µs
        # of encoder age before compute. 511.8 µs remain for grant delay.
        p = Publication(5173, 5973, 10173, 5173, 2000)
        a, b = Session(511), Session(512)
        a.publish(p)
        b.publish(p)
        self.assertEqual((a.completed, a.last_end_us), (1, 6999.2))
        self.assertEqual(b.reason, 'last_encoder')
        b.publish(Publication(10000, 10800, 15000, 10000, 7000))
        self.assertEqual((b.completed, b.blocked_at_read_us), (0, 5173))

    def test_endpoint_expiry_wins_tie(self):
        s = Session(0)
        for now in (5000, 11000, 16000):
            s.publish(Publication(now, now+800, now+5000, now, now-3000))
        self.assertEqual((s.completed, s.reason, s.blocked_at_read_us),
                         (1, 'endpoint_timeout', 11000))

    def test_release_and_grant_have_separate_counts(self):
        r = compare(fixture(50))
        self.assertEqual(r['publications'], 33)
        self.assertEqual([s['completed'] for s in r['trials']], [33]*5 + [0])
        self.assertEqual(r['trials'][-1]['reason'], 'last_imu')
        self.assertTrue(all(s['completed'] == 0 for s in
                            compare(fixture(50), supported=False)['trials']))
        for fault in ('late_drive', 'abandon', 'drive_fault'):
            r = compare(fixture(50), fault=fault)
            self.assertIsNotNone(r['controller_lock'])
            self.assertEqual(r['trials'][0]['completed'], 8)

    def test_overlapping_capture_rejected(self):
        data = fixture(50)
        data['end'][1] = 1500
        with self.assertRaises(ValueError):
            compare(data)


if __name__ == '__main__':
    unittest.main()
