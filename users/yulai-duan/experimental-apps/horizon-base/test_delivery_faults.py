"""Run python -B -m unittest test_delivery_faults for an offline loss sweep.

Compare modeled microsecond bounds to enumerated receiver events. No drive I/O.
"""
from dataclasses import replace
from itertools import product
import unittest

import numpy as np

from command_delivery import transmit
from delivery_faults import CHANNELS, POLL, Publication, bounds, compare, fixture


def releases(*reads):
    return [Publication(at, at+800, at+5000, at, at-2750) for at in reads]


class SilentLoss(unittest.TestCase):
    def test_every_receiver_against_exhaustive_nonuniform_clock(self):
        pubs = releases(5000, 9800, 14900, 19810)
        result = bounds(pubs, poll_us=2250, wait_us=4)
        gaps, groups, missed, recovery, echoes = [], [], [], [], []
        lags = {channel: [] for channel in CHANNELS}
        for i in (1, 2):
            for waits in product(range(5), repeat=3):
                a, b, c = [transmit(p, wait_us=w).ends
                           for p, w in zip(pubs[i-1:i+2], waits, strict=True)]
                for j, channel in enumerate(CHANNELS):
                    fresh = b[:j]+b[j+1:]
                    expiry = a[j]+60000
                    echo = 10*(pubs[i].read+2250) + POLL.finish[j]
                    lags[channel].append(echo-expiry)
                    gaps.extend([b[j]-a[j], c[j]-b[j]])
                    groups.append(max(fresh)-max(a))
                    missed.append(max(fresh)+60000-expiry)
                    recovery.append(c[j]-expiry)
                    echoes.append(echo-min(fresh))
        self.assertEqual(result['single_losses'], 16)
        self.assertEqual(result['healthy_max_gap_us'], max(gaps)/10)
        self.assertEqual(result['max_after_group_expiry_us'], max(groups)/10)
        self.assertEqual(result['max_after_missed_expiry_us'], max(missed)/10)
        self.assertEqual(result['max_receipt_minus_missed_expiry_us'], (max(missed)-60000)/10)
        self.assertEqual(result['min_next_receipt_after_expiry_us'], min(recovery)/10)
        self.assertEqual(result['first_refresh_to_echo_max_us'], max(echoes)/10)
        for channel, values in lags.items():
            row = result['by_missed_drive'][channel]
            self.assertEqual(row['echo_minus_expiry_min_us'], min(values)/10)
            self.assertEqual(row['echo_minus_expiry_max_us'], max(values)/10)

    def test_no_wait_matches_prior_group_timeout_and_slot_skew(self):
        r = bounds(releases(5000, 10000, 15000), poll_us=2250, wait_us=0)
        self.assertEqual(r['max_refresh_skew_us'], 386.4)
        self.assertEqual(r['max_after_group_expiry_us'], 5000)
        self.assertEqual(r['max_after_missed_expiry_us'], 5386.4)
        self.assertEqual(r['min_next_receipt_after_expiry_us'], 4000)
        self.assertEqual(r['expiry_before_or_at_echo_for_all_waits'], 8)

    def test_healthy_tie_rejected_and_missing_drive_can_expire_before_echo(self):
        pubs = releases(5000, 10317, 15317)
        with self.assertRaisesRegex(ValueError, 'time out'):
            bounds(pubs, poll_us=2250, wait_us=683)
        r = bounds(pubs, poll_us=2250, wait_us=682)
        self.assertEqual(r['healthy_max_gap_us'], 5999)
        self.assertEqual(r['expiries_before_or_at_next_receipt'], 8)

    def test_last_receipt_can_follow_another_drives_expiry(self):
        pubs = releases(5000, 10200, 15200)
        for wait, gap in [(400, -13.6), (413, -0.6), (414, 0.4), (683, 269.4)]:
            r = bounds(pubs, poll_us=2250, wait_us=wait)
            self.assertEqual(r['max_receipt_minus_missed_expiry_us'], gap)

    def test_stale_or_overlapping_baseline_rejected(self):
        pubs = releases(5000, 10000, 15000)
        for invalid in (pubs[:2], releases(5000, 9249, 14249),
                        [pubs[0], replace(pubs[1], encoder=6000), pubs[2]]):
            with self.assertRaises(ValueError):
                bounds(invalid, poll_us=2250, wait_us=683)
        for poll, wait in [(1999, 0), (2250, -1), (2250, 685), (2250, True)]:
            with self.assertRaises(ValueError):
                bounds(pubs, poll_us=poll, wait_us=wait)

    def test_actual_controller_excludes_startup_and_refuses_interruption(self):
        data = fixture(50)
        data['end'] = np.arange(50)*5000
        r = compare(data)
        self.assertEqual(r['publications'], 34)
        self.assertEqual(r['single_losses'], 32*8)
        self.assertEqual(r['expiry_before_or_at_echo_for_all_waits'], 32*6)
        self.assertEqual(r['expiry_before_or_at_echo_for_zero_wait'], 32*8)
        self.assertEqual(r['min_feedback_slack_us'], 750)
        data['tag'] = np.zeros(50, dtype=int)
        data['tag'][30] = 1
        with self.assertRaisesRegex(ValueError, 'lock'):
            compare(data)


if __name__ == '__main__':
    unittest.main()
