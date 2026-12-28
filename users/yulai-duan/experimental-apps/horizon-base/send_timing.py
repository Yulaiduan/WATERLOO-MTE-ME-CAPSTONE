"""Screen eight-drive command delivery offline with python -B send_timing.py [reports.npz].

Inputs match release_control (read times, Q14 xyzw and Q10 rad/s). JSON reports
counts, timing and worst feedback ages in us. Synthetic command lengths, polling,
task delays and drive behavior are planning inputs only. No device or motor I/O.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random

import numpy as np

from bus_timing import N, REQUEST
from release_control import FAULTS, MASK, PERIOD_US, POLL, POLL_US, fixture, replay, timeline

# Tenths of a us per bus. Assume four command-only frames, no acknowledgments
# beyond the CAN layer. The two buses start together and run in parallel.
BATCH = (N // 2) * REQUEST
BUSY = max(POLL.finish)
LEASE_US = 100000


@dataclass(frozen=True)
class Publication:
    read: int
    ready: int
    expiry: int    # exclusive, including next read, watchdog and goal lease
    imu: int
    encoder: int


def reserve(earliest, staggered):
    """Earliest contiguous command slot, tenths of a us on both buses."""
    if staggered:
        # Both candidates reserve the first 2 ms for commands. No deferred
        # command can fit after the next poll and still meet the IMU bound.
        return earliest
    clock = 10 * POLL_US
    window = earliest - earliest % clock
    start = max(earliest, window + BUSY)
    if start + BATCH > window + clock:
        start = window + clock + BUSY
    return start


def gate(p, at):
    """First violated bound. No rounding down of partial microseconds."""
    if at >= 10*p.expiry:
        return 'withdrawn'
    if at > 10*(p.imu + 2000):
        return 'imu'
    if at > 10*(p.encoder + 5000):
        return 'encoder'
    return None


def screen(publications, staggered, *, phase_us=None, jitter_us=0, seed=7):
    """At most one attempt per publication. No retry, cached command or rearm."""
    if (phase_us is not None and (type(phase_us) is not int or not 0 <= phase_us < PERIOD_US)
            or type(jitter_us) is not int or jitter_us < 0):
        raise ValueError('Expected a phase in [0,5000) us and nonnegative integer jitter')
    rng = Random(seed)
    rejected = Counter()
    first = last = max_gap = None
    sent = max_imu = max_encoder = long_gaps = 0
    for p in publications:
        # A periodic task sees a coincident publication. Delay is a synthetic
        # arbitration/task wait applied after sampling its publication token.
        task = p.ready if phase_us is None else p.ready + (phase_us-p.ready) % PERIOD_US
        delay = rng.randint(0, jitter_us) if jitter_us else 0
        if task >= p.expiry:
            rejected['no_task_before_expiry'] += 1
            continue
        start = reserve((task+delay)*10, staggered)
        finish = start+BATCH
        why = gate(p, start)
        if why:
            rejected['start_'+why] += 1
            continue
        # Check the last endpoint before the first frame. Ages are monotone
        # over this reserved block. Never give credit for a partial batch.
        why = gate(p, finish)
        if why:
            rejected['last_'+why] += 1
            continue
        if staggered and finish > 10*(p.read+POLL_US):
            raise RuntimeError('Command overlaps the next feedback sweep')
        if last is None:
            first = finish
        else:
            if start < last:
                raise RuntimeError('Overlapping commands')
            gap = finish-last
            max_gap = max(max_gap or 0, gap)
            long_gaps += int(gap > 60000)
        last = finish
        sent += 1
        max_imu = max(max_imu, finish-10*p.imu)
        max_encoder = max(max_encoder, finish-10*p.encoder)
    return dict(delivered=sent, vetoes=dict(rejected), phase_us=phase_us, jitter_us=jitter_us,
                first_end_us=first/10 if sent else None, last_end_us=last/10 if sent else None,
                max_imu_us=max_imu/10 if sent else None, max_encoder_us=max_encoder/10 if sent else None,
                max_gap_us=max_gap/10 if max_gap is not None else None, gaps_over_6ms=long_gaps)


def compare(data, *, compute_us=800, supported=True, fault=None):
    reports, end_us = timeline(data)
    reads = [row[0] for row in reports]
    result = dict(visible_reads=len(reads), window_us=end_us, compute_us=compute_us,
                  assumed_support=supported, fault=fault, command_batch_us=BATCH/10,
                  feedback_busy_us=BUSY/10)
    for offset, key in ((None, 'fixed_poll'), (2000, 'staggered_poll'), (2500, 'later_poll')):
        staggered = offset is not None
        publications = []

        def observe(at, frame, accepted):
            read = int(frame.now)
            i = bisect_right(reads, read)
            expiry = min(read + PERIOD_US, accepted + LEASE_US)
            if i < len(reads):
                expiry = min(expiry, reads[i])
            # Restore unwrapped source times, including a pre-origin sweep.
            publications.append(Publication(read, at, expiry, at-((at-frame.imu_time) & MASK),
                                            at-((at-frame.encoder_time) & MASK)))

        stats = replay(reports, end_us, on_read=True, compute_us=compute_us,
                       supported=supported, fault=fault, on_publish=observe, poll_offset_us=offset)
        result[key] = dict(poll_offset_us=offset, publications=stats['valid_publications'],
                           first_lock=stats['first_lock'],
                           tail=stats['silence_after_last_release_us'],
                           periodic=[screen(publications, staggered, phase_us=p)
                                     for p in (0, 1000, 2000, 3000, 4000)],
                           on_publish=[screen(publications, staggered, jitter_us=j)
                                       for j in (0, 400, 800)])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    parser.add_argument('--compute-us', type=int, default=800)
    parser.add_argument('--unknown-support', action='store_true')
    parser.add_argument('--fault', choices=FAULTS)
    args = parser.parse_args()
    options = dict(compute_us=args.compute_us, supported=not args.unknown_support, fault=args.fault)
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            output = compare(source, **options)
    else:
        output = compare(fixture(), **options)
    print(json.dumps(output, indent=2, allow_nan=False))
