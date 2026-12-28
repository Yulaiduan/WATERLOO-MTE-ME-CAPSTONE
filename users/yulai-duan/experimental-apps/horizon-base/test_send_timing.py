"""Run python -B test_send_timing.py for offline command timing regressions.

Synthetic read timestamps, poll windows and fault cases test the C publication
observer and microsecond send bounds. No device, actual CAN frames or motors.
"""
import unittest

import numpy as np

from send_timing import BATCH, BUSY, Publication, compare, fixture, gate, replay, reserve, screen, timeline


def synchronous(n=60):
    data = fixture(n)
    data['end'] = np.arange(n)*5000
    data['tag'] = np.zeros(n, dtype=int)
    return data


class SendTiming(unittest.TestCase):
    def test_observer_leaves_old_replay_unchanged(self):
        stream = timeline(synchronous())
        events = []
        baseline = replay(*stream, on_read=True)
        observed = replay(*stream, on_read=True, on_publish=lambda *args: events.append(args))
        self.assertEqual(observed, baseline)
        self.assertEqual(len(events), 44)
        first, frame, accepted = events[0]
        self.assertEqual((first, frame.now, accepted), (80800, 80000, 80000))

    def test_two_bus_reservation(self):
        self.assertEqual((BUSY, BATCH), (13664, 5152))
        self.assertEqual(reserve(8000, False), 13664)
        self.assertEqual(reserve(20000-BATCH, False), 20000-BATCH)
        self.assertEqual(reserve(20001-BATCH, False), 33664)
        self.assertEqual(reserve(8000, True), 8000)

    def test_recheck_at_send_and_last_frame(self):
        p = Publication(0, 800, 5000, 0, -3000)
        self.assertIsNone(gate(p, 20000))
        self.assertEqual(gate(p, 20001), 'imu')
        self.assertEqual(gate(p, 50000), 'withdrawn')
        for delay, expected in ((1484, {}), (1485, {'last_imu': 1}),
                                (2001, {'start_imu': 1}), (799, {'no_task_before_expiry': 1})):
            row = screen([p], True, phase_us=delay)
            self.assertEqual(row['vetoes'], expected)
        old = Publication(0, 800, 5000, 0, -4000)
        self.assertEqual(screen([old], True)['vetoes'], {'last_encoder': 1})
        expiring = Publication(0, 800, 1315, 0, -2000)
        self.assertEqual(screen([expiring], True)['vetoes'], {'last_withdrawn': 1})

    def test_synchronized_sweeps_and_delayed_read(self):
        data = synchronous()
        data['end'][24:] += 173
        result = compare(data)
        candidate = result['staggered_poll']
        self.assertEqual(candidate['publications'], 44)
        self.assertIsNone(candidate['first_lock'])
        nominal = candidate['on_publish'][0]
        self.assertEqual(nominal['max_encoder_us'], 4488.2)
        self.assertEqual(nominal['max_imu_us'], 1315.2)
        self.assertEqual(nominal['max_gap_us'], 5173)
        self.assertEqual(nominal['delivered'], 44)
        self.assertLess(result['fixed_poll']['on_publish'][0]['delivered'], 44)

        self.assertEqual(result['later_poll']['on_publish'][0]['max_encoder_us'], 3988.2)

    def test_insufficient_time_for_later_poll(self):
        for gap in (4499, 4500):
            data = synchronous()
            data['end'][24:] += gap-5000
            result = compare(data)
            self.assertIsNone(result['staggered_poll']['first_lock'])
            later = result['later_poll']
            if gap == 4499:
                self.assertEqual(later['first_lock']['reason'], 'encoder')
                self.assertEqual(later['on_publish'][0]['delivered'], 8)
            else:
                self.assertIsNone(later['first_lock'])

    def test_drift_and_delay(self):
        result = compare(fixture())
        candidate = result['staggered_poll']
        nominal, jitter, excess = candidate['on_publish']
        self.assertEqual(candidate['publications'], 3983)
        self.assertEqual(nominal['delivered'], 3983)
        self.assertEqual(jitter['delivered'], 3983)
        self.assertLess(excess['delivered'], 3983)
        self.assertEqual(result['fixed_poll']['on_publish'][0]['delivered'], 1367)
        for layout in ('fixed_poll', 'staggered_poll', 'later_poll'):
            stats = result[layout]
            for row in stats['on_publish']+stats['periodic']:
                self.assertEqual(row['delivered']+sum(row['vetoes'].values()), stats['publications'])
                self.assertLessEqual(row['max_imu_us'], 2000)
                self.assertLessEqual(row['max_encoder_us'], 5000)

    def test_stall_and_drive_loss(self):
        for fault, reason in (('abandon', 'cycle'), ('late_drive', 'encoder'),
                              ('stale_imu', 'imu'), ('drive_fault', 'drive_fault')):
            row = compare(synchronous(), fault=fault)['staggered_poll']
            self.assertEqual(row['first_lock']['reason'], reason)
            self.assertEqual(row['on_publish'][0]['last_end_us'], 116315.2)
        for absent in (slice(24,25), slice(24,None)):
            data = synchronous()
            data['tag'][absent] = 1
            row = compare(data)['staggered_poll']
            self.assertEqual(row['first_lock'], dict(at_us=121001, source='timer', reason='cycle'))
            self.assertEqual(row['on_publish'][0]['delivered'], 8)
            self.assertFalse(row['tail'][5000]['valid'])

    def test_unknown_support_and_empty_stream(self):
        data = synchronous()
        denied = compare(data, supported=False)
        data['tag'][:] = 1
        empty = compare(data)
        for result in (empty, denied):
            for layout in ('fixed_poll', 'staggered_poll', 'later_poll'):
                self.assertEqual(result[layout]['publications'], 0)
                self.assertIsNone(result[layout]['on_publish'][0]['last_end_us'])

    def test_invalid_parameters(self):
        for kwargs in [dict(jitter_us=-1), dict(phase_us=5000), dict(phase_us=True)]:
            with self.assertRaises(ValueError):
                screen([], False, **kwargs)
        with self.assertRaises(ValueError):
            replay(*timeline(fixture(3)), on_read=False, poll_offset_us=2000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
