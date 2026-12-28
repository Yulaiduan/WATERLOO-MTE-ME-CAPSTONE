"""Run python -B -m unittest test_imu_signature for offline falsification tests.

Synthetic controller ticks, host ns and frame counts. A generic simulated stall
can match the pattern even though the sensor was never reset.
"""
import unittest

from capture_trigger import MS
from imu_signature import assess
from restart_audit import CUTOFF, PERIOD
from test_restart_audit import frame


def silence(stalled=0, *, pulse=False, follow=True, altered=False, wait=True, resume=False):
    """Two good reads, a sensor gap, and optional blocked foreground service."""
    data = bytearray()
    chunks = []

    def add(record, ns):
        data.extend(record)
        chunks.append((ns, len(record)))

    count = 0
    for i in range(7+stalled+int(follow)):
        due = 10000+i*PERIOD
        ns = 5*i*MS
        if i < 2 or (resume and i == 7+stalled):
            anchor = due-100
            add(frame(0x72, [(3, 'B', 0x84), (11, 'B', 42), (12, 'I', anchor),
                             (26, 'B', 32), (28, 'HH', 5000, count)]), ns)
            count += 1
        if i == 2 and pulse:
            add(frame(0x75, [(2, 'BB', 1, 1), (8, 'I', anchor+500)]), ns)
        late = i >= 7 and i < 7+stalled
        lag = CUTOFF if late else 10
        flags = 1 if i < 2 else 2 if not late and wait else 0
        decision = due+(CUTOFF if flags == 2 else lag)
        selected = anchor+int(altered and i == 7+stalled)
        add(frame(0x73, [(2, 'BB', flags, int(i >= 2)),
                         (4, 'IIII', i, due, due+lag, decision),
                         (26, 'II', selected, decision+20)]), ns)
        add(frame(0x74, [(4, 'II', i, 10000)]), ns)
    return bytes(data), chunks


class Signature(unittest.TestCase):
    def test_plain_nonreset_silence_is_not_enough(self):
        result = assess(*silence())
        self.assertEqual(result['host_silence_triggers'], 1)
        self.assertEqual(result['at_least_five_timeouts'], 1)
        self.assertEqual(result['matches'], [])

    def test_nonreset_foreground_stall_can_match(self):
        result = assess(*silence(3))
        match, = result['matches']
        self.assertEqual(match['cutoff_dispatches'], 3)
        self.assertEqual(match['pulse_tags'], 0)
        self.assertFalse(match['full_host_window'])
        self.assertFalse(match['later_read_observed'])

    def test_tags_cannot_create_or_suppress_matches(self):
        self.assertFalse(assess(*silence(pulse=True))['matches'])
        a, = assess(*silence(4))['matches']
        b, = assess(*silence(4, pulse=True))['matches']
        self.assertEqual(dict(a, pulse_tags=1), b)

    def test_threshold_and_cropped_tail(self):
        report = assess(*silence(2))
        self.assertEqual(report['matches_by_minimum_length'], {'2': 1, '3': 0, '4': 0, '5': 0})
        self.assertFalse(assess(*silence(4, follow=False))['matches'])

    def test_require_wait_and_same_last_real_read(self):
        for condition in (dict(wait=False), dict(altered=True), dict(resume=True)):
            with self.subTest(**condition):
                self.assertFalse(assess(*silence(4, **condition))['matches'])

    def test_corrupt_record_is_rejected(self):
        data, chunks = silence(3)
        with self.assertRaisesRegex(ValueError, 'CRC'):
            assess(data[:7]+bytes([data[7]^1])+data[8:], chunks)
