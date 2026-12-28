"""Run python -B receiver_budget.py [reports.npz ...] for offline application budgets.

Read IMU timer counts and attitude as in report_clock. Model two virtual buses,
application latency and clock error in µs. JSON gives whole-µs wait ceilings and
single-batch stress counts. No measured receiver limits, hardware or motion.
"""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from bus_timing import REQUEST
from release_control import MAX_GAP_US, PERIOD_US, POLL_US, replay, timeline
from report_clock import fixture
from send_timing import BATCH, LEASE_US


@dataclass(frozen=True)
class Timing:
    # Sensitivity inputs only. Processing and grant wait can both start at zero.
    early_us: int = 750
    late_us: int = 850
    processing_us: int = 100
    error_us: int = 25

    def __post_init__(self):
        if (any(type(t) is not int or not 0 <= t <= MAX_GAP_US for t in asdict(self).values())
                or not self.early_us <= self.late_us <= POLL_US):
            raise ValueError('Invalid integer timing bounds')


BASELINE = Timing(800, 800, 0, 0)


def publications(reports, end, poll_us, compute_us):
    """Only successful C outputs. Never infer a budget across a lockout."""
    rows = []

    def publish(at, frame, accepted):
        if at != frame.now+compute_us:
            raise ValueError('Unexpected publication time')
        rows.append((frame.now, frame.imu_time, frame.encoder_time,
                     min(frame.now+PERIOD_US, accepted+LEASE_US)))

    result = replay(reports, end, on_read=True, compute_us=compute_us,
                    poll_offset_us=poll_us, on_publish=publish)
    if result['first_lock'] or len(rows) < 2:
        raise ValueError('Need consecutive valid publications without a controller lock')
    return np.asarray(rows, dtype=np.int64)


def bounds(rows, timing):
    """Read, IMU, encoder and exclusive withdrawal times in integer µs."""
    a = np.asarray(rows)
    if a.ndim != 2 or a.shape[1] != 4 or len(a) < 2 or a.dtype.kind != 'i':
        raise ValueError('Expected two or more timestamp rows')
    if np.any(a < 0) or np.any(a >= 2**32):
        raise ValueError('Use an unwrapped short recording')
    read, imu, enc, expiry = a.astype(np.int64).T
    gaps = np.diff(read)
    if (np.any(imu > read) or np.any(enc > read) or np.any(expiry <= read)
            or gaps.min() < 4000 or gaps.max() > MAX_GAP_US):
        raise ValueError('Invalid feedback clocks or release spacing')

    # All arithmetic through the final comparison is in 0.1 µs ticks.
    # Worst local estimate = true time + E. Add E again to guard against a
    # slow clock. Local elapsed duration can likewise overstate by up to 2E.
    latest = 10*(read+timing.late_us)+BATCH
    app = latest + 10*(timing.processing_us + 2*timing.error_us)
    limit = np.minimum.reduce((10*(imu+2000), 10*(enc+5000), 10*expiry-1))
    wire = np.minimum(10*(read+POLL_US), limit)-latest
    if wire.min() < 0:
        raise ValueError('Potential wire rejection even with no grant delay')
    jitter = timing.late_us-timing.early_us+timing.processing_us+2*timing.error_us
    ttl = 10*(MAX_GAP_US-gaps-jitter)
    # A watchdog tie is too late. A missed first slot and a refreshed last
    # slot differ by another three frame times, even across parallel buses.
    skew = BATCH-REQUEST
    margins = dict(wire=int(wire.min()), imu=int((10*(imu+2000)-app).min()),
                   encoder=int((10*(enc+5000)-app).min()),
                   lease=int((10*expiry-1-app).min()), watchdog=int(ttl.min())-1)
    healthy = min(margins.values())//10
    ordered = min(healthy, (int(ttl.min())-skew-1)//10)

    def stress(wait):
        # Independent counterfactuals. Previous command was as early as
        # possible and all eight applied it. Count this batch only.
        late = app+10*wait
        sent = wire >= 10*wait
        slots = (late[:, None] - np.arange(4)*REQUEST <= limit[:, None]).sum(axis=1)
        watchdog = np.r_[True, ttl > 10*wait]
        good = sent & watchdog
        return dict(wait_us=wait, sender_veto=int((~sent).sum()),
                    watchdog_block=int((sent & ~watchdog).sum()),
                    age_block_all=int((good & (slots == 0)).sum()),
                    age_block_some=int((good & (slots > 0) & (slots < 4)).sum()),
                    all_eight=int((good & (slots == 4)).sum()),
                    same_drive_expiry_margin_us=int(ttl.min())/10-wait,
                    missed_first_expiry_margin_us=(int(ttl.min())-skew-10*wait)/10)

    waits = sorted({150, 400, 683, healthy, healthy+1, ordered, ordered+1})
    return dict(assumptions=asdict(timing), batches=len(a), max_read_gap_us=int(gaps.max()),
                per_limit_us={k: v//10 for k, v in margins.items()},
                max_all_eight_us=healthy if healthy >= 0 else None,
                max_before_missed_expiry_us=ordered if ordered >= 0 else None,
                trials=[stress(w) for w in waits if w >= 0])


def compare(data, timing=Timing()):
    reports, end = timeline(data)
    result = []
    for poll in (POLL_US, 2250):
        slack = min(b[0]-a[0] for a, b in zip(reports, reports[1:]))-poll-POLL_US
        if slack < 0:
            raise ValueError('Feedback window overlaps the next release')
        rows = publications(reports, end, poll, 800)
        for compute in {timing.early_us, timing.late_us}-{800}:
            other = publications(reports, end, poll, compute)
            if not np.array_equal(rows, other):
                raise ValueError('Changing publication timing changed controller eligibility')
        result.append(dict(poll_us=poll, min_feedback_slack_us=slack,
                           baseline=bounds(rows, BASELINE), study=bounds(rows, timing)))
    return dict(reports=len(reports), policies=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recordings', nargs='*', type=Path)
    for name, value in asdict(Timing()).items():
        parser.add_argument('--'+name.replace('_', '-'), type=int, default=value)
    args = vars(parser.parse_args())
    files = args.pop('recordings')
    settings = Timing(**args)
    results = []
    for source in files:
        with np.load(source, allow_pickle=False) as data:
            results.append(compare(data, settings))
    print(json.dumps(results or [compare(fixture(), settings)], indent=2, allow_nan=False))
