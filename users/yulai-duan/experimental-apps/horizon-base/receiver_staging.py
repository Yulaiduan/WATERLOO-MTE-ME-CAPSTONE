"""Run python -B receiver_staging.py [reports.npz ...] to screen timed activation.

Input clocks follow report_clock. JSON gives microsecond bounds and synthetic
fault counts for two virtual buses. No measured receiver behavior or drive I/O.
"""
import argparse
import json

import numpy as np

from bus_timing import REQUEST
from command_delivery import transmit
from mock_drives import CHANNELS
from receiver_budget import Timing, bounds, publications
from receiver_emulator import Receiver
from release_control import MAX_GAP_US, PERIOD_US, POLL, POLL_US, timeline
from report_clock import fixture
from send_timing import BATCH, Publication, gate

TIMING = Timing()
POLL_AT = 2250
TARGET = 1750   # hypothetical local activation offset from the read
WAKE = 50       # extra scheduling delay in [0, WAKE] after the timestamp
ERROR = TIMING.error_us


def screen(rows, wait_us=150):
    """Compute a whole-µs interval with staging strictly before the local target."""
    if type(wait_us) is not int or not 0 <= wait_us <= POLL_US:
        raise ValueError('Invalid wait')
    immediate = bounds(rows, TIMING)
    read, imu, enc, expiry = np.asarray(rows, dtype=np.int64).T
    wire = 10*(TIMING.late_us + wait_us) + BATCH
    # Earliest possible target is on a fast clock. Local activation then
    # occurs at target + [0, WAKE]. Guard this local time by one error bound.
    first = (wire + 10*(TIMING.processing_us+ERROR))//10 + 1
    limit = np.minimum.reduce((imu+2000, enc+5000, expiry-1)) - read
    last = int(limit.min()) - WAKE - ERROR
    skew = WAKE + 2*ERROR
    # Local watchdog counts from activation in the same mapped timebase.
    # Earliest old expiry versus latest new activation on different receivers.
    margin = MAX_GAP_US-immediate['max_read_gap_us']-skew
    possible = first <= last and wire <= 10*POLL_US and margin > 0
    return dict(batches=len(read), wait_us=wait_us, max_read_gap_us=immediate['max_read_gap_us'],
                direct_us=dict(max_skew=(BATCH-REQUEST)/10+TIMING.processing_us,
                               latest=(wire+10*TIMING.processing_us)/10,
                               max_ordered_wait=immediate['max_before_missed_expiry_us']),
                target_interval_us=[first, last] if possible else None,
                passes=possible and first <= TARGET <= last,
                timed_us=dict(max_skew=skew, latest=TARGET+WAKE+ERROR,
                              before_target=(10*(TARGET-ERROR-TIMING.processing_us)-wire)/10,
                              freshness=last-TARGET, before_missed_expiry=margin))


def compare(data):
    reports, end = timeline(data)
    if any(b[0]-a[0] < POLL_AT+POLL_US for a, b in zip(reports, reports[1:])):
        raise ValueError('Feedback overlaps the next release')
    rows = publications(reports, end, POLL_AT, TIMING.early_us)
    if not np.array_equal(rows, publications(reports, end, POLL_AT, TIMING.late_us)):
        raise ValueError('Controller eligibility changed with publication time')
    return dict(reports=len(reports), trials=[screen(rows, w) for w in (150, 163, 164, 259, 260)])


def trial(*, wait_us=150, pause_us=0, stall=None, echo='active'):
    """Synthetic A, B, C. B alone can be interrupted or accepted without activation."""
    if echo not in ('active', 'accepted'):
        raise ValueError('Unknown echo field')
    if stall is not None and (type(stall) is not int or not 0 <= stall < len(CHANNELS)):
        raise ValueError('Unknown stalled receiver')
    drives = [Receiver() for _ in CHANNELS]
    for d in drives:
        d.neutral(1)
    releases = (0, 5000, 10200, 15200)
    results = []
    for seq in range(1, 4):
        read = releases[seq]
        p = Publication(read, read + (TIMING.early_us if seq == 1 else TIMING.late_us),
                        read+PERIOD_US, read-1, releases[seq-1]+POLL_AT)
        batch = transmit(p, wait_us=wait_us if seq == 2 else 0,
                         wheel_pause_us=pause_us if seq == 2 else 0)
        due = 10*(read+TARGET)
        accepted = matches = 0
        actions, missed = [], []
        for i, d in enumerate(drives):
            # Fixed offsets in this example. First hip acts earliest, last
            # hip latest. The last wheel has the earliest staging cutoff.
            offset = -10*ERROR if i == 3 else 10*ERROR
            act = due + (10*WAKE if i == 3 else 0)
            if i < len(batch.ends):
                ready = batch.ends[i] + offset + (0 if seq == 1 else 10*TIMING.processing_us)
                d.expire(ready)
                if ready < due and d.accept(1, seq):
                    accepted += 1
                    d.expire(act)
                    if not (seq == 2 and stall == i) and not d.locked and not gate(p, act+10*ERROR):
                        d.activate(act)
                        actions.append(act-offset-10*read)
            if seq == 2 and d.active != seq:
                missed.append(d.deadline-offset-10*read)
            # Echo the field sampled at this drive's poll request. A latched
            # accepted sequence alone can outlive both activation and expiry.
            d.expire(10*(read+POLL_AT)+POLL.start[i]+offset)
            matches += getattr(d, echo) == seq
        results.append(dict(received=len(batch.ends), accepted=accepted, activated=len(actions),
                            spread_us=(max(actions)-min(actions))/10 if actions else None,
                            last_activation_us=max(actions)/10 if actions else None,
                            missed_expiry_us=min(missed)/10 if missed else None,
                            matches=matches, transport_fault=batch.fault))
        if batch.fault or matches < len(drives):
            break
    return dict(wait_us=wait_us, pause_us=pause_us, stall=stall, echo=echo, batches=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recordings', nargs='*')
    clocks = []
    for path in parser.parse_args().recordings:
        with np.load(path, allow_pickle=False) as data:
            clocks.append(compare(data))
    cases = [trial(pause_us=w) for w in (0, 109, 110, 800)]
    cases.extend(trial(stall=i, echo=e) for i in range(len(CHANNELS)) for e in ('active', 'accepted'))
    print(json.dumps(dict(target_us=TARGET, extra_delay_us=WAKE, clock_error_us=ERROR,
                          poll_us=POLL_AT, clock_checks=clocks or [compare(fixture())],
                          synthetic=cases), indent=2, allow_nan=False))
