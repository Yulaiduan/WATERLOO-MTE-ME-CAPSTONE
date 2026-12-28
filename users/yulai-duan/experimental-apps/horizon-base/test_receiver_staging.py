"""Run python -B -m unittest test_receiver_staging for offline timing checks.

Integer µs reads, simulated wire events and local watchdogs. No drive I/O.
"""
from itertools import product
import unittest

import numpy as np

from command_delivery import transmit
from receiver_staging import compare, fixture, screen, trial
from send_timing import Publication, gate


def pair():
    return [[5000, 4999, 2250, 10000], [10200, 10199, 7250, 15200]]


class Staging(unittest.TestCase):
    def test_interval_endpoints_against_sender_and_receivers(self):
        p = Publication(10200, 11050, 15200, 10199, 7250)
        ends = transmit(p, wait_us=150).ends
        self.assertEqual(screen(pair())['target_interval_us'], [1641, 1924])
        for t in (1640, 1641, 1750, 1924, 1925):
            due = 10*(p.read+t)
            outcomes = []
            for end, process, offset, jitter in product(ends, (0, 100), (-25, 25), (0, 50)):
                ready = end+10*(process+offset)
                actual = due+10*(jitter-offset)
                outcomes.append(ready < due and gate(p, actual) is None)
            self.assertEqual(all(outcomes), 1641 <= t <= 1924)

    def test_skew_and_expiry_extremes(self):
        rows = pair()
        timing = screen(rows)['timed_us']
        # Local oscillator reads the same activation and expiry timebase.
        acts = [r[0]+1750+delay-offset for r, delay, offset in
                product(rows, (0, 50), (-25, 25))]
        self.assertEqual(timing['max_skew'], max(acts[:4])-min(acts[:4]))
        self.assertEqual(timing['before_missed_expiry'], min(acts[:4])+6000-max(acts[4:]))
        self.assertEqual(trial()['batches'][1]['spread_us'], 100)
        missed = trial(stall=0)['batches'][1]
        self.assertEqual(missed['missed_expiry_us']-missed['last_activation_us'], 700)
        rows[1] = [10900, 10899, 8500, 15900]  # isolate a watchdog tie
        self.assertIsNone(screen(rows)['target_interval_us'])

    def test_age_and_exclusive_withdrawal(self):
        rows = pair()
        rows[1][2] = 7025  # inclusive 5 ms encoder age
        self.assertTrue(screen(rows)['passes'])
        rows[1][3] = 12025  # same instant as exclusive lease end
        self.assertFalse(screen(rows)['passes'])
        self.assertEqual(screen(rows)['target_interval_us'], [1641, 1749])

    def test_grant_wait_and_mid_batch_pause(self):
        for wait in (150, 163, 164, 259, 260):
            self.assertEqual(screen(pair(), wait)['passes'], wait < 260)
            self.assertEqual(trial(wait_us=wait)['batches'][1]['activated'], 8 if wait < 260 else 7)
        for pause, frames, activated in ((109, 8, 8), (110, 8, 7), (800, 6, 6)):
            runs = trial(pause_us=pause)['batches']
            self.assertEqual((runs[1]['received'], runs[1]['activated']), (frames, activated))
            self.assertEqual(len(runs), 3 if activated == 8 else 2)

    def test_acceptance_echo_hides_failed_activation_at_every_position(self):
        for i in range(8):
            active = trial(stall=i)['batches']
            accepted = trial(stall=i, echo='accepted')['batches']
            self.assertEqual([r['activated'] for r in active], [8, 7])
            self.assertEqual([r['activated'] for r in accepted], [8, 7, 7])
            self.assertEqual((active[1]['accepted'], active[1]['matches']), (8, 7))
            self.assertEqual((accepted[1]['accepted'], accepted[1]['matches']), (8, 8))

    def test_report_replay_and_feedback_overlap(self):
        data = fixture(60)
        data['end'] = np.arange(60)*5000
        data['end'][30:] += 200
        first = compare(data)['trials'][0]
        self.assertEqual(first['timed_us']['before_missed_expiry'], 700)
        self.assertEqual(first['direct_us']['max_ordered_wait'], 163)
        data['end'][40] -= 751
        with self.assertRaisesRegex(ValueError, 'overlaps'):
            compare(data)

    def test_bad_faults_and_waits(self):
        for params in (dict(wait_us=True), dict(stall=8), dict(pause_us=-1), dict(echo='wire')):
            with self.assertRaises(ValueError):
                trial(**params)
        for bad in (True, 0.5, -1, 2001):
            with self.assertRaises(ValueError):
                screen(pair(), bad)
