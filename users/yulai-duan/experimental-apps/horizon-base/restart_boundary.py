"""Compare terminal IMU silence with the end of an archived STM32 bench run.

Run python -B restart_boundary.py --help for the local capture and image paths.
Print only aggregate timing in ticks and ms, counts and image comparisons.
No device access. An untimed debugger frame cannot establish reset cause or time.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import struct

import numpy as np

from restart_audit import PERIOD, WIDTH, audit, decode, field, require


def continuity(raw, chunks):
    """Cross-check controller time against host receipt of the two last records."""
    summary = audit(raw)
    require('terminal' in summary, 'Need a terminal IMU outage')
    _, ticks, status, _, start, trailing = decode(raw)
    boot = field(status, 8)
    require((boot == boot[0]) & (field(ticks, 8) == boot + PERIOD * field(ticks, 4)),
            'Controller time origin changed or disagrees with the schedule')
    kinds = np.frombuffer(raw, np.uint8, count=len(raw)-start-trailing,
                          offset=start).reshape(-1, WIDTH)[:, 1]
    require(kinds[-1] == 0x74, 'Unpaired capture tail')
    # Host timestamps mark the chunk containing the final byte of a frame.
    # Use cumulative byte counts, including a possible partial first frame.
    sensor_end = start + (int(np.flatnonzero(kinds == 0x72)[-1])+1)*WIDTH
    status_end = len(raw)-trailing
    total = 0
    sensor_ns = status_ns = last_ns = first_tail_ns = None
    longest_gap = 0
    for stamp, count in chunks:
        ns, size = int(stamp), int(count)
        require(size > 0 and ns >= 0 and (last_ns is None or ns >= last_ns),
                'Invalid host chunk length or time')
        if total < sensor_end <= total+size:
            sensor_ns = ns
        if total < status_end <= total+size:
            status_ns = ns
        if total < status_end and last_ns is not None:
            longest_gap = max(longest_gap, ns-last_ns)
        if total+size > status_end and first_tail_ns is None:
            first_tail_ns = ns
        total += size
        last_ns = ns
    require(total == len(raw) and sensor_ns is not None and status_ns is not None,
            'Chunk log does not cover the recording')
    n = summary['terminal']['timeouts']
    return dict(decisions=len(ticks), first_timeout_index=len(ticks)-n,
                last_index=len(ticks)-1, fixed_time_origin=True,
                vetoed=n, accepted_during_veto=summary['terminal']['further_goals'],
                ticks_since_final_read=summary['terminal']['observed_ticks'],
                last_sensor_to_last_status_rx_ms=(status_ns-sensor_ns)/1e6,
                max_chunk_gap_through_status_ms=longest_gap/1e6,
                unparsed_tail_bytes=trailing,
                first_tail_rx_after_status_ms=None if not trailing else (first_tail_ns-status_ns)/1e6,
                last_tail_rx_after_status_ms=None if not trailing else (last_ns-status_ns)/1e6)


def image_check(log, flash, ram, verification, staged):
    """Match one debugger frame against the verified Thumb reset vector and RAM image."""
    require(verification['match_both_backups'] is True and verification['restored'] is True
            and len(flash) == verification['saved_readback_bytes'] == 524288
            and hashlib.sha256(flash).hexdigest() == verification['sha256'],
            'Unverified flash image')
    require(hashlib.sha256(ram).hexdigest() == staged['ram2.elf'] and len(ram) >= 52
            and ram[:7] == b'\x7fELF\x01\x01\x01' and struct.unpack_from('<HH', ram, 16) == (2, 40)
            and struct.unpack_from('<HH', ram, 42) == (32, 1), 'Unverified RAM image')
    entry, pos = struct.unpack_from('<II', ram, 24)
    require(pos+32 <= len(ram), 'Missing program header')
    kind, offset, base, physical, size, memory, flags, _ = struct.unpack_from('<8I', ram, pos)
    require(kind == 1 and base == physical == 0x20000000 and flags == 5 and
            8 <= size == memory <= 8192 and offset+size <= len(ram) and
            entry == struct.unpack_from('<I', ram, offset+4)[0] and entry & 1 and
            base <= entry-1 < base+size, 'Unexpected RAM layout')
    vector = struct.unpack_from('<I', flash, 4)[0]
    require(vector & 1 and 0x08000000 <= vector-1 < 0x08000000+len(flash),
            'Unexpected flash reset vector')
    clean = re.sub(r'\x1b\[[0-9;]*m', '', log)
    frames = re.findall(r'^\s*Frame 0:\s*(.*)$', clean, re.MULTILINE)
    require(len(frames) == 1 and 'Firmware exited unexpectedly: Exception' in clean,
            'Need one interrupted debugger session')
    pcs = {int(x, 16) & ~1 for x in re.findall(r'@\s*(0x[0-9a-fA-F]+)', frames[0])}
    require(len(pcs) == 1, 'Missing or conflicting frame address')
    pc, = pcs
    return dict(frame_matches_flash_entry=pc == vector-1, frame_inside_ram_image=base <= pc < base+size,
                probe_read_fault='SwdApFault' in clean, frame_timestamp_known=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', type=Path, help='Interrupted session with incomplete/ and probe.log')
    parser.add_argument('flash', type=Path, help='Read-only original flash backup')
    parser.add_argument('ram', type=Path, help='Staged ram2.elf for this session')
    args = parser.parse_args()
    folder = args.session / 'incomplete'
    with (folder / 'chunks.csv').open(newline='') as f:
        timeline = continuity((folder / 'serial.bin').read_bytes(), csv.reader(f))
    status = json.loads((args.session / 'status.json').read_text())
    require(status['state'] == 'FAILED' and status['error'] == 'Debugger ended unexpectedly. Check probe.log'
            and status['states'] == timeline['decisions'] and status['before_verified'] is True
            and status['after_verified'] is True, 'Unexpected termination status')
    images = image_check((args.session / 'probe.log').read_text(), args.flash.read_bytes(),
                         args.ram.read_bytes(), json.loads((args.session / 'live-verification.json').read_text()),
                         json.loads((args.session / 'staged.json').read_text()))
    print(json.dumps(dict(timeline=timeline, images=images), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
