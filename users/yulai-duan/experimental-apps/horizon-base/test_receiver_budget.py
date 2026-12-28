"""Run python -B -m unittest test_receiver_budget for synthetic timing checks.

Compare integer-µs ceilings against direct command sends, endpoint gate checks
and independent watchdog comparisons at 0.1 µs resolution. No hardware I/O.
"""
from itertools import product
import unittest

import numpy as np

from command_delivery import transmit
from receiver_budget import BASELINE, Timing, bounds, compare, fixture
from send_timing import Publication, gate


def pair(gap=5200, poll=2250):
    t = 5000+gap
    return [[5000, 4999, poll, 10000], [t, t-1, 5000+poll, t+5000]]


def trial(result, wait):
    return next(t for t in result['trials'] if t['wait_us'] == wait)


class ReceiverBudget(unittest.TestCase):
    def test_original_zero_cost_ceilings(self):
        for poll, healthy in ((2000, 484), (2250, 683)):
            row = bounds(pair(poll=poll), BASELINE)
            self.assertEqual(row['max_all_eight_us'], healthy)
            self.assertEqual(row['max_before_missed_expiry_us'], 413)
        self.assertEqual(bounds(pair(5173, 2000), BASELINE)['max_all_eight_us'], 511)

    def test_independent_event_extremes(self):
        timing = Timing()
        first, last = pair()
        row = bounds([first, last], timing)
        for w in (150, 163, 164, 400, 483, 484):
            margins, healthy = [], []
            for a, b, d, e, offset in product((750, 850), (750, 850), (0, 100), (0, 100), (-25, 25)):
                old = transmit(Publication(first[0], first[0]+a, first[3], *first[1:3]))
                p = Publication(last[0], last[0]+b, last[3], *last[1:3])
                new = transmit(p, wait_us=w)
                self.assertIsNone(new.fault)
                prior = [end+10*(d-25+6000) for end in old.ends]
                current = [end+10*(e+offset) for end in new.ends]
                healthy.append(all(now < expiry and gate(p, now+250) is None
                                   for now, expiry in zip(current, prior, strict=True)))
                margins.append(min(prior)-max(current))
            self.assertEqual(all(healthy), w <= row['max_all_eight_us'])
            self.assertEqual(min(margins)/10, trial(row, w)['missed_first_expiry_margin_us'])
            self.assertEqual(min(margins) > 0, w <= row['max_before_missed_expiry_us'])

    def test_first_unprotected_batch_can_be_partial(self):
        result = bounds(pair(), Timing())
        self.assertEqual(trial(result, 483)['all_eight'], 2)
        self.assertEqual(trial(result, 484)['age_block_some'], 2)
        self.assertEqual(trial(result, 683)['sender_veto'], 2)
        p = Publication(10200, 11050, 15200, 10199, 7250)
        self.assertEqual([gate(p, t+1500) for t in transmit(p, wait_us=484).ends],
                         [None, None, None, 'imu']*2)

    def test_expiry_tie_and_no_ordered_wait(self):
        r = bounds(pair(5400, 2500), Timing())
        self.assertEqual(r['max_all_eight_us'], 349)
        self.assertIsNone(r['max_before_missed_expiry_us'])
        self.assertEqual(trial(r, 350)['watchdog_block'], 1)
        self.assertEqual(trial(r, 350)['same_drive_expiry_margin_us'], 0)
        self.assertIsNone(bounds(pair(), Timing(processing_us=700))['max_all_eight_us'])

    def test_guarded_lease_and_signed_clock_error(self):
        rows = pair()
        rows[-1][-1] = 12000
        self.assertEqual(bounds(rows, Timing())['max_all_eight_us'], 284)
        # A conservative local guard consumes up to twice the mapping error.
        self.assertEqual(bounds(rows, Timing(error_us=0))['max_all_eight_us'], 334)
        rows[-1][-1] = 10900
        with self.assertRaisesRegex(ValueError, 'wire rejection'):
            bounds(rows, Timing())

    def test_public_replay_and_silence(self):
        data = fixture(60)
        data['end'] = np.arange(60)*5000
        data['end'][30:] += 200
        early, late = compare(data)['policies']
        self.assertEqual(early['study']['max_all_eight_us'], 284)
        self.assertEqual(late['study']['max_all_eight_us'], 484)
        self.assertEqual(late['study']['max_before_missed_expiry_us'], 163)
        data['tag'] = np.zeros(60, dtype=int)
        data['tag'][27] = 1
        with self.assertRaisesRegex(ValueError, 'overlap|lock'):
            compare(data)

    def test_malformed_times_and_invalid_assumptions(self):
        for rows in (pair()[:1], pair(3000), pair(7000), np.asarray(pair(), float)):
            with self.assertRaises(ValueError):
                bounds(rows, Timing())
        for params in ((900, 800), (750, 850, -1), (750, 850, 0, True)):
            with self.assertRaises(ValueError):
                Timing(*params)
