"""Run python -B -m unittest test_goal_timing to check the offline goal audit.

Inputs are constructed 42-byte MCU records, virtual host times in ns and
matching goal packets. No electrical timing, command release or device I/O.
"""
from binascii import crc_hqx
import struct
import unittest

import numpy as np

from goal_timing import CUTOFF, PERIOD, WIRE, limits, study
from test_restart_audit import frame


def sample(*, rejected=False, leak=False, offset=0):
    """Two accepted commands. The second is held across two status reports."""
    raw = bytearray(b'x')
    chunks = []
    boot = 20000
    host = [offset + i*PERIOD*1000+4_900_000 for i in range(8)]

    def add(data, ns):
        raw.extend(data)
        chunks.append((ns, len(data)))

    for i in range(2):
        add(frame(0x72, [(3, 'B', 0x84), (11, 'B', 42), (12, 'I', 5000+i*5000),
                         (26, 'B', 32), (28, 'HH', 5000, i)]), offset)
    chunks[0] = (offset, 43)
    for i in range(8):
        due = boot+i*PERIOD
        lag = CUTOFF if 2 <= i <= 4 else 2348 if i == 5 else 10
        add(frame(0x73, [(2, 'BB', 0 if lag == CUTOFF else 2, 1),
                         (4, 'IIII', i, due, due+lag, due+CUTOFF),
                         (26, 'II', 10000, due+CUTOFF+3)]), host[i]-1000)
        n = int(i >= 1)+int(i >= 5)
        bad = int(rejected and i == 7)
        at = (0, boot+5250, boot+5*PERIOD+2341)[n]
        add(frame(0x74, [(3, 'B', 2 if bad else int(n > 0)), (4, 'III', i, boot, int(n > 0)),
                         (16, 'HHH', n, n, bad), (26, 'I', at), (36, 'bBH', -n, int(leak), n+bad)]),
            host[i])
    log = []
    for i, n in ((0, 1), (2, 2), (6, 3)):
        if n == 3 and not rejected:
            break
        wire = WIRE.pack(b'\xb6\x49', 42, 1 if n == 1 else 2, boot, 1, i, n, -n, 20, 0)
        crc = crc_hqx(wire[:-2], 0xffff) ^ int(n == 3)
        log.append(dict(event='send', index=i, ns=host[i]+100000, host_ns=host[i],
                        written_ns=host[i]+150000, expected_result=2 if n == 3 else 1,
                        wire=(wire[:-2]+struct.pack('<H', crc)).hex()))
    return bytes(raw), chunks, log


class GoalTiming(unittest.TestCase):
    def test_bounds_include_true_delay_under_offset_and_drift(self):
        rng = np.random.default_rng(50)
        # Each tick lasts between 980 and 1020 ns on the host clock.
        ns = np.cumsum(rng.integers(980, 1021, size=200000))+50_000_000_000
        ticks = np.arange(1000, 190000, 2000)
        acceptance = ns[ticks]+rng.integers(0, 980, size=len(ticks))
        attempt = acceptance-rng.integers(0, 800000, size=len(ticks))
        finish = ticks+500
        receipt = ns[finish]+rng.integers(0, 300000, size=len(ticks))
        low, high = limits(attempt, ticks, finish, receipt, 980)
        self.assertTrue(np.all((low <= acceptance-attempt) & (acceptance-attempt <= high)))

    def test_timestamps_and_causal_order(self):
        result = study(*sample(rejected=True))
        self.assertEqual((result['accepted'], result['rejected'], result['over_10ms']), (2, 1, 1))
        row, = result['possible_over_10ms']
        self.assertEqual((row['source'], row['receipt'], row['intervening_statuses']), (2, 5, 2))
        self.assertEqual(row['acceptance_to_dispatch_ticks'], 7)
        self.assertTrue(row['all_timeouts'] and row['held_read'] and row['after_cutoff_at_source'])
        self.assertEqual(row['attempt_to_accept_ns'][0], 22165*980-10030000)
        self.assertEqual(row['write_return_to_accept_ns'][0], row['attempt_to_accept_ns'][0]-50000)
        self.assertEqual(row['attempt_to_accept_ns'][1], 14945000-1573*980)

    def test_host_time_origin_and_split_frame(self):
        raw, chunks, log = sample(offset=10**14)
        ns, size = chunks[7]
        chunks[7:8] = [(ns-800, size-1), (ns, 1)]
        self.assertEqual(study(raw, chunks, log), study(*sample()))

    def test_slower_floor_does_not_imply_delay(self):
        result = study(*sample(), floor_ns=850)
        self.assertEqual(result['over_10ms'], 0)
        self.assertEqual(len(result['possible_over_10ms']), 1)

    def test_bad_clock_floor(self):
        for value in (True, -1, 0, 980.0, 1800):
            with self.assertRaises(ValueError):
                study(*sample(), floor_ns=value)

    def test_wrong_wire_or_status(self):
        for key, value in (('wire', '00'*22), ('host_ns', 0), ('index', 1),
                           ('written_ns', 0), ('expected_result', 2)):
            raw, chunks, log = sample()
            log[-1][key] = value
            with self.assertRaises(ValueError):
                study(raw, chunks, log)

    def test_missing_bytes_goals_or_veto(self):
        raw, chunks, log = sample()
        with self.assertRaisesRegex(ValueError, 'count'):
            study(raw, chunks[:-1], log)
        with self.assertRaisesRegex(ValueError, 'receipt order'):
            study(raw, chunks, log[:-1])
        with self.assertRaisesRegex(ValueError, 'veto'):
            study(*sample(leak=True))
