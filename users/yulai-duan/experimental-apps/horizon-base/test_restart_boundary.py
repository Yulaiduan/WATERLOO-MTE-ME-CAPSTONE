"""Run python -B -m unittest test_restart_boundary with synthetic byte counts and clocks.

Verify timestamp attribution, image provenance and rejection of inconsistent evidence.
These tests do not run firmware or establish a physical reset.
"""
from binascii import crc_hqx
import hashlib
import struct
import unittest

from restart_boundary import continuity, image_check, WIDTH
from test_restart_audit import recording


def stream(change_at=None):
    raw = bytearray(recording())
    for offset in range(0, len(raw), WIDTH):
        if raw[offset+1] == 0x74:
            index = struct.unpack_from('<I', raw, offset+4)[0]
            struct.pack_into('<I', raw, offset+8, 8300 + int(index == change_at))
            struct.pack_into('<H', raw, offset+40, crc_hqx(raw[offset:offset+40], 0xffff))
    return raw


def images():
    flash = bytearray(524288)
    struct.pack_into('<I', flash, 4, 0x08000101)
    ram = bytearray(128)
    ram[:7] = b'\x7fELF\x01\x01\x01'
    struct.pack_into('<HH', ram, 16, 2, 40)
    struct.pack_into('<II', ram, 24, 0x20000011, 52)
    struct.pack_into('<HH', ram, 42, 32, 1)
    struct.pack_into('<8I', ram, 52, 1, 96, 0x20000000, 0x20000000, 32, 32, 5, 4)
    struct.pack_into('<I', ram, 100, 0x20000011)
    return (flash, ram, dict(restored=True, match_both_backups=True, saved_readback_bytes=len(flash),
                            sha256=hashlib.sha256(flash).hexdigest()), {'ram2.elf': hashlib.sha256(ram).hexdigest()})


LOG = 'Firmware exited unexpectedly: Exception\nSwdApFault\nFrame 0: <unknown @ 0x08000100> @ \x1b[1m0x8000100\x1b[0m\n'


class Boundary(unittest.TestCase):
    def test_split_records_and_partial_tail(self):
        raw = b'xy' + stream()
        log = [(1, 85), (2, 1), (5000002, len(raw)-86), (10000002, 1), (11000002, 1)]
        row = continuity(raw+b'ab', log)
        self.assertEqual((row['vetoed'], row['last_sensor_to_last_status_rx_ms']), (4, 5))
        self.assertEqual(row['max_chunk_gap_through_status_ms'], 5)
        self.assertEqual((row['first_tail_rx_after_status_ms'], row['last_tail_rx_after_status_ms']), (5, 6))

    def test_tail_in_final_chunk_and_no_tail(self):
        raw = stream()
        self.assertIsNone(continuity(raw, [(0, len(raw))])['first_tail_rx_after_status_ms'])
        self.assertEqual(continuity(raw+b'x', [(0, len(raw)+1)])['first_tail_rx_after_status_ms'], 0)

    def test_reject_invalid_clock_length_or_boot(self):
        raw = stream()
        for chunks in ([(1, 1), (0, len(raw)-1)], [(0, len(raw)-1)], [(1, 0)]):
            with self.assertRaises(ValueError):
                continuity(raw, chunks)
        with self.assertRaisesRegex(ValueError, 'time origin'):
            continuity(stream(2), [(1, len(raw))])

    def test_frame_is_distinct_from_ram_and_not_a_timestamp(self):
        row = image_check(LOG, *images())
        self.assertTrue(row['frame_matches_flash_entry'] and row['probe_read_fault'])
        self.assertFalse(row['frame_inside_ram_image'] or row['frame_timestamp_known'])
        ram = image_check(LOG.split('Frame')[0]+'Frame 0: @ 0x20000010', *images())
        self.assertTrue(ram['frame_inside_ram_image'])
        self.assertFalse(ram['frame_matches_flash_entry'])

    def test_reject_inconsistent_frames_and_wrong_images(self):
        for log in (LOG+LOG, LOG.replace('0x8000100', '0x8000200'), 'Exited by user request'):
            with self.assertRaises(ValueError):
                image_check(log, *images())
        for i in (0, 1):
            inputs = images()
            inputs[i][-1] ^= 1
            with self.assertRaisesRegex(ValueError, 'Unverified'):
                image_check(LOG, *inputs)
