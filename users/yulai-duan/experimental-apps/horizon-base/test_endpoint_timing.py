"""Run python -B -m unittest test_endpoint_timing. Integer µs synthetic clocks.

Verify timing bounds and partial-batch outcomes. These are offline assumptions.
"""
from dataclasses import replace
import unittest

import numpy as np

from command_delivery import transmit
from endpoint_timing import Publication, compare, examples, exposure, fixture, margin


def clock(gap=5000):
    data = fixture(50)
    data['end'] = np.arange(50)*5000
    data['end'][30:] += gap-5000
    return data


class EndpointTiming(unittest.TestCase):
    def test_bound_matches_sender_at_and_beyond_cutoffs(self):
        p = Publication(5000, 5800, 10000, 5000, 2000)
        for sample, expected in [(p, 684), (replace(p, imu=4999), 683),
                                 (replace(p, encoder=1827), 511),
                                 (replace(p, expiry=6399), 83)]:
            wait, _ = margin(sample)
            self.assertEqual(wait, expected)
            self.assertIsNone(transmit(sample, wait_us=wait).fault)
            self.assertTrue(transmit(sample, wait_us=wait+1).fault)

    def test_later_poll_releases_encoder_margin(self):
        early, mid, late = compare(clock(5173))['policies']
        self.assertEqual([p['max_fixed_wait_us'] for p in (early, mid, late)],
                         [511, 684, 684])
        self.assertEqual([p['min_poll_slack_us'] for p in (early, mid, late)],
                         [1000, 750, 500])
        by_wait = {s['wait_us']:s for s in early['trials']}
        self.assertEqual(by_wait[511]['completed'], 34)
        self.assertEqual(by_wait[512]['stopped_at_us'], 150173)
        self.assertEqual(by_wait[512]['failure'], 'last_encoder')

    def test_earlier_read_can_break_a_late_poll(self):
        early, mid, late = compare(clock(4499))['policies']
        self.assertEqual(early['publications'], mid['publications'])
        self.assertIsNone(mid['controller_lock'])
        self.assertEqual(late['min_poll_slack_us'], -1)
        self.assertEqual(late['controller_lock']['reason'], 'encoder')
        self.assertIsNone(late['max_fixed_wait_us'])

    def test_variable_gap_expiry_wins_tie(self):
        row = compare(clock(5500))['policies'][-1]
        self.assertEqual(row['max_fixed_wait_us'], 684)
        self.assertEqual(row['max_variable_wait_us'], 499)

    def test_ready_is_distinct_from_read_end(self):
        data = clock()
        self.assertIsNone(compare(data)['policies'][0]['edge_to_final_us'])
        data['edge'] = data['end'] - 1575
        row = compare(data)['policies'][0]
        self.assertEqual(row['read_peak_us'], 1315.2)
        self.assertAlmostEqual(row['edge_to_final_us']['median'], 2890.2)
        self.assertEqual(row['edge_to_final_us']['over_2ms_with_zero_compute'], 34)
        data['edge'] = data['end'] - 1484
        row = compare(data)['policies'][0]
        self.assertEqual(row['edge_to_final_us']['over_2ms_with_zero_compute'], 0)

    def test_missing_sample_never_rearms(self):
        for missing in (1, 459):
            # One lost report or a 2.30 s gap, then 31 fresh readings.
            data = fixture(61 + missing)
            data['end'] = np.arange(61 + missing)*5000
            data['tag'] = np.zeros(61 + missing, dtype=int)
            data['tag'][30:30+missing] = 1
            data['edge'] = data['end'] - 1500
            for row in compare(data)['policies']:
                self.assertEqual(row['controller_lock'],
                                 dict(at_us=151001, source='timer', reason='cycle'))
                self.assertEqual(row['publications'], 14)
                self.assertEqual(row['trials'][0]['completed'], 14)
                self.assertIsNone(row['max_variable_wait_us'])

    def test_reject_bad_edge_clock(self):
        due = clock()['end']
        for edge in (due+1, due-5001, due[:-1], due.astype(float), np.zeros_like(due)):
            with self.assertRaises(ValueError):
                compare(dict(clock(), edge=edge))

    def test_receiver_consequences(self):
        r = examples()
        self.assertEqual(r['complete']['group_updates'], 1)
        self.assertEqual(r['complete']['individual_first_us'], 928.8)
        self.assertEqual(r['complete']['individual_last_us'], 1315.2)
        for case, count in [('missing', 7), ('arbitration', 6)]:
            row = r[case]
            self.assertEqual(row['individual_updates'], count)
            self.assertEqual(row['group_updates'], 0)
            self.assertEqual(row['group_expiry_us'], 2315.2)
            self.assertEqual(row['last_expiry_difference_us'], 5000)
            self.assertEqual(sum(t > 6000 for t in row['individual_expiry_us']), count)

    def test_expired_receiver_rejects_new_frame(self):
        p = Publication(5000, 5800, 10000, 5000, 2000)
        with self.assertRaises(ValueError):
            exposure(p, Publication(11000, 11800, 16000, 11000, 8000))
        with self.assertRaises(ValueError):
            exposure(p, p)


if __name__ == '__main__':
    unittest.main()
