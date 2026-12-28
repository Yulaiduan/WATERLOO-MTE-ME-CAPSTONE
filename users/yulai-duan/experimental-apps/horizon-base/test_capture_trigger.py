"""Run python -B -m unittest test_capture_trigger to check synthetic byte timelines.

Only CRC-framed test records and host ns are exercised. No USB or signal capture.
"""
import unittest

from capture_trigger import MS, PERIOD, WIDTH, screen
from test_restart_audit import frame


def sample(n=6, fresh=(0, 1), times=None, wrong_read=False):
    blocks, chunks = [], []
    count = 0
    for i in range(n):
        due = 10000+i*PERIOD
        stamp = times[i] if times else i*5*MS
        if i in fresh:
            read = due-100
            blocks.append(frame(0x72, [(3, 'B', 0x84), (11, 'B', 42),
                                      (12, 'I', read), (26, 'B', 32), (28, 'HH', 5000, count)]))
            count += 1
            chunks.append((stamp, WIDTH))
        blocks.append(frame(0x73, [(2, 'BB', int(i in fresh), int(i not in fresh)),
                                  (4, 'II', i, due), (26, 'I', read+int(wrong_read))]))
        blocks.append(frame(0x74, [(4, 'II', i, 10000)]))
        chunks.append((stamp, 2*WIDTH))
    return b''.join(blocks), chunks


class Capture(unittest.TestCase):
    def test_latched_inclusive_threshold_and_rearm(self):
        a, b = screen(*sample(11, fresh=(0, 1, 6)))['triggers']
        self.assertEqual([a['trigger_ms'], b['trigger_ms']], [15, 40])
        self.assertEqual(a['imu_gap_ms'], 25)
        self.assertIsNone(b['imu_gap_ms'])
        self.assertEqual(a['age_ms'], 10)
        self.assertEqual(a['held_read_timeouts'], 4)
        self.assertFalse(b['complete'])

    def test_clock_tie_and_matching_anchor(self):
        self.assertFalse(screen(*sample(4, fresh=(0, 1, 3)))['triggers'])
        self.assertFalse(screen(*sample(wrong_read=True))['triggers'])
        row, = screen(*sample(5, times=[0, 5*MS, 10*MS, 15*MS-1, 20*MS]))['triggers']
        self.assertEqual(row['age_ms'], 15)

    def test_startup_and_unparsed_post_stop_bytes(self):
        raw, chunks = sample(5, fresh=(0, 4))
        chunks[0] = (0, WIDTH)
        chunks[1] = (MS, 2*WIDTH)
        result = screen(raw+b'z', chunks+[(10**10, 1)])
        self.assertEqual(result['ignored_tail_bytes'], 1)
        self.assertFalse(result['triggers'])
        self.assertEqual(result['link_gaps'], 0)

    def test_whole_link_blackout_needs_further_status(self):
        first = screen(*sample(3, times=[0, 5*MS, 15*MS]))
        self.assertEqual(first['link_gaps'], 1)
        self.assertFalse(first['triggers'])
        hit, = screen(*sample(4, times=[0, 5*MS, 15*MS, 20*MS]))['triggers']
        self.assertEqual(hit['age_ms'], 15)

    def test_final_byte_timestamp_and_clipped_window(self):
        raw, chunks = sample()
        chunks[5:6] = [(15*MS, 2*WIDTH-1), (16*MS, 1)]
        hit, = screen(raw, chunks)['triggers']
        self.assertEqual(hit['trigger_ms'], 16)
        self.assertEqual((hit['pre_ms'], hit['post_ms']), (16, 9))

    def test_long_capture(self):
        a, = screen(*sample(900, fresh=tuple(range(250))+tuple(range(270, 900))))['triggers']
        self.assertTrue(a['complete'])
        self.assertEqual((a['pre_ms'], a['post_ms']), (1000, 3000))
        self.assertEqual((a['imu_reports'], a['status_records']), (780, 800))

    def test_full_span_with_internal_blackout_is_incomplete(self):
        times = [i*5*MS + (4000*MS if i >= 257 else 0) for i in range(260)]
        hit, = screen(*sample(260, fresh=tuple(range(250))+(258, 259), times=times))['triggers']
        self.assertTrue(hit['spans_window'])
        self.assertEqual(hit['window_link_gaps'], 1)
        self.assertFalse(hit['complete'])

    def test_blackout_starting_at_upper_endpoint_is_outside(self):
        # Trigger at 1255 ms. The next gap begins at exactly 4255 ms.
        times = [i*5*MS + (100*MS if i >= 852 else 0) for i in range(900)]
        result = screen(*sample(900, fresh=tuple(range(250))+tuple(range(270, 900)), times=times))
        hit, = result['triggers']
        self.assertEqual(result['link_gaps'], 1)
        self.assertEqual(hit['window_link_gaps'], 0)
        self.assertTrue(hit['complete'])

    def test_timeline_integrity(self):
        raw, chunks = sample()
        for bad in (chunks[:-1], [(0, 0)], list(reversed(chunks)), [(0, len(raw)+1)]):
            with self.assertRaises(ValueError):
                screen(raw, bad)
