"""Run python -B -m unittest test_restart_audit. Synthetic ticks test offline decoding only."""
from binascii import crc_hqx
import struct
import unittest

from restart_audit import audit, compare, CUTOFF, PERIOD, WIDTH


def frame(kind, fields):
    raw = bytearray(WIDTH)
    raw[0:2] = bytes([0xa7, kind])
    for offset, fmt, *vals in fields:
        struct.pack_into('<' + fmt, raw, offset, *vals)
    struct.pack_into('<H', raw, 40, crc_hqx(raw[:40], 0xffff))
    return bytes(raw)


def recording(tagged=False, leak=0, monitor=False, pulse=True):
    stream = bytearray()
    anchor = 8000
    for i in range(2):
        stream.extend(frame(0x72, [(3, 'B', 0x84), (4, 'h', -32 * i),
                                   (10, 'BB', i, 42), (12, 'IHHH', 1500 + i * 5000, 5, 245, 1250),
                                   (26, 'B', 32), (28, 'HH', 5000, i), (38, 'h', 16384)]))
    for i, lag in enumerate((2, CUTOFF, CUTOFF + 7, 1200, 4)):
        due = anchor + 300 + PERIOD * i
        if tagged and i == 1:
            if pulse:
                stream.extend(frame(0x75, [(2, 'BB', 1, 1), (8, 'I', anchor + 650)]))
            stream.extend(frame(0x75, [(2, 'BB', 2, 1), (8, 'I', anchor + 1200)]))
        if tagged and i == 3:
            stream.extend(frame(0x75, [(2, 'BB', 3, 1), (16, 'IH', due + lag - 20, 284),
                                       (36, 'I', anchor + 2500)]))
        now = due + lag if i == 0 else due + max(CUTOFF, lag)
        flags = (1 if i == 0 else 2 if lag < CUTOFF else 0) | (16 if monitor and i == 1 else 0)
        stream.extend(frame(0x73, [(2, 'BB', flags, int(i > 0)),
                                  (4, 'IIII', i, due, due + lag, now),
                                  (26, 'II', anchor, now + 20)]))
        stream.extend(frame(0x74, [(2, 'B', 0x18 if monitor else 0),
                                  (4, 'I', i), (18, 'H', i), (30, 'I', leak), (38, 'H', i)]))
        if tagged and i == 3:
            stream.extend(frame(0x75, [(2, 'BB', 3, 1), (16, 'IH', due + lag + 640, 5),
                                       (28, 'BBB', 1, 0, 1)]))
    return bytes(stream)


class RestartAudit(unittest.TestCase):
    def test_includes_short_dispatch_after_cutoff(self):
        result = audit(b'abc' + recording() + b'xy')
        self.assertEqual((result['prefix_bytes'], result['trailing_bytes']), (3, 2))
        self.assertEqual(result['terminal']['timeouts'], 4)
        self.assertEqual(result['terminal']['further_goals'], 4)
        burst, = result['bursts']
        self.assertEqual((burst['delayed_decisions'], burst['tail_lag_ticks']), (2, 1200))
        self.assertTrue(burst['tail_waited'])
        self.assertEqual(burst['next_edge_estimate_ticks'], 3500)
        self.assertEqual(burst['nonzero_gyro'], 1)
        self.assertNotIn('monitor', result)

    def test_compare_inside_and_outside(self):
        controls = audit(recording(tagged=True))
        burst, = controls['bursts']
        self.assertEqual(burst['tail_after_transfer_ticks'], 20)
        incident = audit(recording())
        with self.assertRaises(ValueError):
            compare(incident, controls)
        controls['bursts'].append(dict(burst, tail_after_release_ticks=9999))
        controls['pulses'] += 1
        result = compare(incident, controls)
        self.assertEqual(result['release_equivalent_ticks'][0], 1200)
        self.assertEqual(result['inside_estimated_report_interval'], [True, False])

    def test_unverified_pulse(self):
        with self.assertRaisesRegex(ValueError, 'reset sequence'):
            audit(recording(tagged=True, pulse=False))

    def test_crc_and_pairing(self):
        damaged = bytearray(recording())
        damaged[9] ^= 1
        with self.assertRaisesRegex(ValueError, 'CRC'):
            audit(damaged)
        with self.assertRaisesRegex(ValueError, 'Incomplete capture'):
            audit(recording()[:-WIDTH])

    def test_veto(self):
        with self.assertRaisesRegex(ValueError, 'Output during veto'):
            audit(recording(leak=1))

    def test_health_bits_are_separate(self):
        result = audit(recording(monitor=True))
        self.assertEqual(result['monitor']['self_check_cycles'], 5)
        self.assertEqual(result['monitor']['reset_pin_flags'], 1)
        self.assertEqual(result['monitor']['mcu_supply_flags'], 0)
        self.assertEqual(result['deadline_misses'], 0)
