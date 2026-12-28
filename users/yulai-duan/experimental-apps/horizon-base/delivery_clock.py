"""Run python -B delivery_clock.py [reports.npz] for a causal timing replay.

Use report_clock timer counts, µs/count, Q14 xyzw and Q10 rad/s. Print
aggregate command completions and first failure in µs. No motion, physical
CAN, or measured actuator response. Each delay trial uses one session.
"""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from command_delivery import transmit
from release_control import MAX_GAP_US, PERIOD_US, POLL_US, replay, timeline
from send_timing import LEASE_US, Publication
from report_clock import fixture


@dataclass
class Session:
    wait_us: int
    completed: int = 0
    last_end_us: float | None = None
    max_gap_us: float | None = None
    blocked_at_read_us: int | None = None
    reason: str | None = None

    def publish(self, p):
        """No retry or implicit restart. The timeout wins a tie with a new batch."""
        if self.reason is not None:
            return
        batch = transmit(p, wait_us=self.wait_us)
        if batch.fault:
            self.reason = batch.fault
        else:
            if self.last_end_us is not None:
                gap = batch.last - round(10*self.last_end_us)
                if gap >= 10*MAX_GAP_US:
                    self.reason = 'endpoint_timeout'
                else:
                    self.max_gap_us = max(self.max_gap_us or 0., gap/10)
            if self.reason is None:
                self.completed += 1
                self.last_end_us = batch.last / 10
        if self.reason:
            self.blocked_at_read_us = p.read


def compare(data, *, supported=True, fault=None):
    reports, until = timeline(data)
    # This screen models the previous 2 ms sweep and the first 2 ms of the
    # next slot. Reject traces that require overlapping command/read events.
    if any(b[0]-a[0] < POLL_US for a, b in zip(reports, reports[1:])):
        raise ValueError('Overlapping IMU reads require a finer event model')
    trials = [Session(wait) for wait in (0, 400, 511, 512, 684, 685)]

    def dispatch(at, frame, accepted):
        expiry = min(frame.now + PERIOD_US, accepted + LEASE_US)
        publication = Publication(frame.now, at, expiry, frame.imu_time, frame.encoder_time)
        for trial in trials:
            trial.publish(publication)

    status = replay(reports, until, on_read=True, supported=supported, fault=fault,
                    poll_offset_us=POLL_US, on_publish=dispatch)
    return dict(reads=len(reports), publications=status['valid_publications'],
                controller_lock=status['first_lock'], tail=status['silence_after_last_release_us'],
                trials=[asdict(trial) for trial in trials])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    args = parser.parse_args()
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            result = compare(source)
    else:
        result = compare(fixture())
    print(json.dumps(result, indent=2, allow_nan=False))
