"""Run python -B endpoint_timing.py [reports.npz] to audit drive timing offline.

Use report_clock inputs plus optional data-ready edge counts on the same MCU
clock. JSON distinguishes measured read duration from simulated publication,
feedback polls and command frames (microseconds). No device access or motion.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from command_delivery import transmit
from delivery_clock import Session
from release_control import MAX_GAP_US, PERIOD_US, POLL_US, replay, timeline
from report_clock import fixture
from send_timing import BATCH, LEASE_US, Publication


def edge_clock(data):
    """Map dispatch to data-ready times, relative to the first read, before rounding."""
    if 'edge' not in data:
        return {}
    edges, ends = np.asarray(data['edge']), np.asarray(data['end'])
    if (edges.dtype.kind != 'i' or edges.shape != ends.shape or
            np.any(edges > ends) or np.any(edges[1:] <= edges[:-1]) or
            np.any(edges[1:] < ends[:-1])):
        raise ValueError('Expected ordered, nonoverlapping edge and read counts')
    scale, origin = float(data['scale']), int(ends[0])
    return {math.ceil((int(end)-origin)*scale): (int(edge)-origin)*scale
            for edge, end in zip(edges, ends, strict=True)}


def margin(p):
    """Largest integer grant wait preserving every cutoff in transmit().

    A lease is exclusive. IMU and encoder bounds and the reserved command
    window are inclusive. Later polling does not extend the command window.
    """
    deadlines = dict(imu=10*(p.imu+2000), encoder=10*(p.encoder+5000),
                     slot=10*(p.expiry)-1, window=10*(p.read+POLL_US))
    last = min(deadlines.values())
    return (last-10*p.ready-BATCH)//10, [k for k, t in deadlines.items() if t == last]


def exposure(prev, current, *, drop_last=False, wheel_pause_us=0):
    """Compare one interrupted batch with the preceding successful batch.

    Each hypothetical independent receiver holds the latest frame until its
    own timeout. The alternative only refreshes on an all-drive commit.
    Times are relative to the current read. No claim about drive firmware.
    """
    old = transmit(prev)
    if old.fault or old.last > 10*current.read:
        raise ValueError('Need a complete prior batch before this read')
    new = transmit(current, drop_last=drop_last, wheel_pause_us=wheel_pause_us)
    ttl = 10*MAX_GAP_US
    if any(t >= before+ttl for t, before in zip(new.ends, old.ends)):
        raise ValueError('Receiver already timed out before a new frame')
    if new.last is not None and new.last >= old.last+ttl and not new.fault:
        raise ValueError('Group timer expired before completion')
    # transmit emits hip frames first, then wheel frames, even when parallel.
    # Its two modeled partial outcomes omit only a suffix of wheel frames.
    arrivals = new.ends + old.ends[len(new.ends):]
    group = old.last if new.fault else new.last
    def relative(at):
        return (at-10*current.read)/10
    return dict(fault=new.fault, group_updates=int(not new.fault),
                individual_updates=len(new.ends),
                individual_first_us=relative(min(new.ends)) if new.ends else None,
                individual_last_us=relative(new.last) if new.ends else None,
                individual_expiry_us=[relative(t+ttl) for t in arrivals],
                group_expiry_us=relative(group+ttl),
                last_expiry_difference_us=(max(arrivals)-group)/10)


def audit(reports, until, edges, *, poll_us, compute_us=800, supported=True):
    """Compare fixed and independently varying waits without peeking at future reads."""
    if any(b[0]-a[0] < POLL_US for a, b in zip(reports, reports[1:])):
        raise ValueError('Overlapping command reservations')
    trials = [Session(w) for w in (0, 400, 484, 485, 511, 512, 683, 684)]
    worst = previous = gap_limit = None
    peak_encoder = peak_read = 0
    edge_ages = []
    impossible = 0

    def dispatch(at, frame, accepted):
        nonlocal worst, previous, gap_limit, peak_encoder, peak_read, impossible
        p = Publication(frame.now, at, min(frame.now+PERIOD_US, accepted+LEASE_US),
                        frame.imu_time, frame.encoder_time)
        for trial in trials:
            trial.publish(p)
        # Bounds use every C publication. A failed baseline or locked session
        # invalidates the whole-window budget even if some frames were fresh.
        bound, causes = margin(p)
        if worst is None or bound < worst['wait_us']:
            worst = dict(wait_us=bound, at_read_us=p.read, limits=causes)
        if previous is not None:
            # A previous zero wait and a current maximum wait maximize gap.
            limit = MAX_GAP_US - (at-previous) - 1
            gap_limit = limit if gap_limit is None else min(gap_limit, limit)
        previous = at
        last = 10*at+BATCH
        peak_encoder = max(peak_encoder, last-10*p.encoder)
        peak_read = max(peak_read, last-10*p.imu)
        if edges:
            edge_ages.append(last/10-edges[p.read])
            impossible += int(p.read+BATCH/10-edges[p.read] > 2000)

    status = replay(reports, until, on_read=True, poll_offset_us=poll_us,
                    compute_us=compute_us, on_publish=dispatch, supported=supported)
    complete = bool(worst and not status['first_lock'] and not trials[0].reason)
    fixed = worst['wait_us'] if complete else None
    budget = min(fixed, gap_limit) if complete and gap_limit is not None else fixed
    poll_slack = min((b[0]-a[0]-poll_us-POLL_US for a, b in zip(reports, reports[1:])),
                     default=None)
    return dict(poll_us=poll_us, min_poll_slack_us=poll_slack,
                publications=status['valid_publications'],
                controller_lock=status['first_lock'], max_fixed_wait_us=fixed,
                max_variable_wait_us=budget, tightest=worst,
                encoder_peak_us=peak_encoder/10 if worst else None,
                read_peak_us=peak_read/10 if worst else None,
                edge_to_final_us=None if not edge_ages else dict(
                    minimum=min(edge_ages), median=float(np.median(edge_ages)),
                    maximum=max(edge_ages), over_2ms_with_zero_compute=impossible),
                trials=[dict(wait_us=t.wait_us, completed=t.completed,
                             failure=t.reason, stopped_at_us=t.blocked_at_read_us)
                        for t in trials])


def compare(data, *, compute_us=800):
    reports, end = timeline(data)
    edges = edge_clock(data)
    return dict(reads=len(reports), compute_us=compute_us, batch_us=BATCH/10,
                policies=[audit(reports, end, edges, poll_us=p, compute_us=compute_us)
                          for p in (POLL_US, 2250, 2500)])


def examples():
    """Synthetic consecutive releases. Remove all traffic after the second batch."""
    prev = Publication(5000, 5800, 10000, 5000, 2000)
    p = Publication(10000, 10800, 15000, 10000, 7000)
    return dict(complete=exposure(prev, p), missing=exposure(prev, p, drop_last=True),
                arbitration=exposure(prev, p, wheel_pause_us=800))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    parser.add_argument('--compute-us', type=int, default=800)
    args = parser.parse_args()
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            result = compare(source, compute_us=args.compute_us)
    else:
        result = compare(fixture(), compute_us=args.compute_us)
    print(json.dumps(dict(timing=result, receivers=examples()), indent=2, allow_nan=False))
