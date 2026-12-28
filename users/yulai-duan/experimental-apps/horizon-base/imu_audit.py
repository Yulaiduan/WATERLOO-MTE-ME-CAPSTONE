"""python -B imu_audit.py [timing.npz] prints a motor-off timing comparison.
Without a file, simulate a 200.24 Hz source against a 200 Hz local loop.
The optional NPZ holds controller timer counts and us/count. See context/imu-timing.md.
Attitude is fixed level in this timing-only replay. No actuator decisions are made.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from bridge import Sample
from imu_selector import Report, Selector


def synthetic(ticks=4000):
    """Independent phases drift, so the freshest report occasionally skips a count."""
    due = np.arange(ticks)*5000
    end = np.rint(np.arange(-2, ticks*2)*1e6/200.24).astype(np.int64)
    latest = np.searchsorted(end, due, side='right')-1
    # Illustrative decision logic waits for a read when the previous one is old.
    decision = np.where(due-end[latest] <= 2000, due, end[latest+1])
    idx = np.arange(len(end))
    return dict(due=due, decision=decision, finish=decision+800, end=end,
                count=idx % 65536, packet=idx % 256, tag=np.zeros_like(idx), scale=1.)


def on_report(end, scale, compute_us=800):
    """Upper bound on opportunity, with dispatch at every read completion.

    Read completion drives this hypothetical schedule, with no CPU queue, encoder
    waits or upstream latency. Rejected cycles are counted, never shifted later.
    """
    if not np.isfinite(compute_us) or compute_us < 0:
        raise ValueError('Invalid workload')
    gaps = np.diff(end)*scale
    if not len(gaps):
        return None
    return dict(intervals=len(gaps), min_us=float(gaps.min()), max_us=float(gaps.max()),
                interval_outside_4_to_6ms=int(np.sum((gaps < 4000) | (gaps > 6000))),
                modeled_compute_us=compute_us,
                overruns_next_report=int(np.sum(compute_us >= gaps)),
                age_over_2ms=bool(compute_us > 2000))


def audit(data, start, stop):
    """Evaluate continuity and three distinct timing checks on [start,stop)."""
    scale = float(data['scale'])
    due, decision, finish, end, count, packet, tag = (
        np.asarray(data[k]) for k in ('due','decision','finish','end','count','packet','tag'))
    if not (np.isfinite(scale) and scale > 0 and 0 <= start < stop <= len(due)
            and due.shape == decision.shape == finish.shape and due.ndim == 1
            and end.shape == count.shape == packet.shape == tag.shape and end.ndim == 1
            and all(v.dtype.kind == 'i' for v in (end, decision, due, finish))
            and np.all(np.diff(due) > 0) and np.all(np.diff(decision) > 0)
            and np.all(due <= decision) and np.all(decision <= finish)
            and np.all(np.diff(end) > 0)):
        raise ValueError('Expected ordered local timestamps and complete arrays')
    if any(a.dtype.kind not in 'iu' or np.any(a < 0) or np.any(a > m)
           for a,m in [(count,65535),(packet,255),(tag,255)]):
        raise ValueError('Invalid report counters or exclusion tags')

    inbox, j = Selector(), 0
    indexes = []
    rejected = 0
    raw_age_rejections = 0
    before_faults = 0
    last = None
    for i in range(stop):
        if i == start:
            before_faults = inbox.stats.faults
        while j < len(end) and end[j] <= decision[i]:
            if tag[j] == 0:
                last = j
                inbox.push(Report(math.floor(end[j]*scale), int(count[j]), int(packet[j]),
                                  1, (0,0,0,16384), (0,0,0)))
            j += 1
        # Preserve sub-us resolution until subtraction. For this timing-only
        # call the selector tests an integer age relative to the stored end.
        # Cadence and deadlines below use the original, unmodified ticks.
        if last is None:
            current = inbox.take(Sample(now=math.ceil(decision[i]*scale)))
        else:
            age = math.ceil((int(decision[i])-int(end[last]))*scale)
            if age >= 2**32:
                raise ValueError('Read age exceeds the 32-bit replay clock')
            current = inbox.take(Sample(now=inbox.stats.latest.end_us+age))
        if i >= start:
            if last is None:
                raise ValueError('No initial data before window')
            indexes.append(last)
            rejected += int(not current.imu_ok)
            if not current.imu_ok and (decision[i]-end[last])*scale <= 2000:
                raw_age_rejections += 1

    span = slice(start,stop)
    selected = end[indexes]
    deltas = np.diff(decision[span])*scale
    durations = (finish[span]-due[span])*scale
    visible = end[indexes[0]:indexes[-1]+1][tag[indexes[0]:indexes[-1]+1] == 0]
    # If two successive selections span a skipped arrival, a necessary condition
    # for both to meet a 2 ms read-age limit and at most 6 ms separation is
    # end[k+2] - end[k] <= 8 ms, even with zero execution time.
    skip_gaps = (visible[2:]-visible[:-2])*scale
    tail_us = float((decision[stop-1]-selected[-1])*scale)
    return dict(ticks=stop-start,
                terminal_silence_us=tail_us, terminal_timeout=tail_us > 6000,
                on_report=on_report(visible, scale),
                shortest_two_intervals_us=float(skip_gaps.min()) if len(skip_gaps) else None,
                stream_faults=inbox.stats.faults-before_faults,
                selected_nonunit=int(np.count_nonzero(
                    np.diff(count[indexes].astype(np.int64)) % 65536 != 1)),
                selector_rejections=rejected,
                rejected_within_age_bound=raw_age_rejections,
                decision_age_over_2ms=int(np.sum((decision[span]-selected)*scale > 2000)),
                finish_age_over_2ms=int(np.sum((finish[span]-selected)*scale > 2000)),
                interval_outside_4_to_6ms=int(np.sum((deltas < 4000) | (deltas > 6000))),
                finish_over_5ms=int(np.sum(durations >= 5000)),
                max_due_to_finish_us=float(max(durations)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    parser.add_argument('--start', type=int, default=0)
    parser.add_argument('--stop', type=int)
    args = parser.parse_args()
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            inputs = {k: source[k] for k in ('scale','due','decision','finish','end','count','packet','tag')}
    else:
        inputs = synthetic()
    stop = args.stop if args.stop is not None else len(inputs['due'])
    print(json.dumps(audit(inputs, args.start, stop), indent=2))
