"""Run python -B delivery_faults.py [reports.npz] for silent receiver loss.

Use report_clock inputs (timer counts, µs/count, Q14 xyzw, Q10 rad/s).
Print JSON timing bounds in µs for single missed drive updates. Feedback
echoes, holds and expiry are modeled. No hardware access or stop model.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from command_delivery import transmit
from mock_drives import CHANNELS
from release_control import MAX_GAP_US, PERIOD_US, POLL, POLL_US, replay, timeline
from report_clock import fixture
from send_timing import LEASE_US, Publication


def bounds(publications, *, poll_us, wait_us):
    """Lose one middle receipt in each triple, retaining all eight wire frames.

    The two buses share a grant delay in [0, wait_us] per release. Every
    timing difference is affine in two independent delays, so its extrema
    occur at the interval ends. Work in 0.1 µs ticks until display.
    """
    if type(poll_us) is not int or not POLL_US <= poll_us <= MAX_GAP_US-POLL_US:
        raise ValueError('Invalid poll offset')
    if type(wait_us) is not int or wait_us < 0:
        raise ValueError('Expected nonnegative integer wait in µs')
    if len(publications) < 3:
        raise ValueError('Need at least three successful publications')
    reads = np.array([p.read for p in publications], dtype=np.int64) * 10
    slack = np.diff(reads) - 10*(poll_us+POLL_US)
    if slack.min() < 0:
        raise ValueError('Feedback would overlap the next read')
    # Grant admission at maximum delay also guarantees earlier grants here.
    # This sender tests the last frame before starting either bus.
    latest = []
    for p in publications:
        batch = transmit(p, wait_us=wait_us)
        if batch.fault:
            raise ValueError(f'Invalid healthy baseline at {p.read} µs: {batch.fault}')
        latest.append(batch.ends)
    latest = np.asarray(latest, dtype=np.int64)
    earliest = latest - 10*wait_us
    ttl = 10*MAX_GAP_US
    healthy_max = (latest[1:]-earliest[:-1]).max()
    if healthy_max >= ttl:
        raise ValueError('Healthy receiver can time out before a new frame')

    # A was complete. B reaches the wire, but one application discards it.
    # C is the next opportunity for a new command if no veto is implemented.
    old_min = earliest[:-2] + ttl
    old_max = latest[:-2] + ttl
    echo = reads[1:-1, None] + 10*poll_us + np.array(POLL.finish)
    # A matching slot on the other bus always survives a single miss.
    # Assert this before using first/last arrival bounds for every loss.
    current = latest[1:-1]
    if not np.array_equal(*np.hsplit(current, 2)):
        raise ValueError('Expected parallel buses with paired slots')
    first = current[:, :1] - 10*wait_us
    last = current[:, -1:]
    # Negative lag: the hypothetical sequence echo precedes timer expiry.
    lag_min, lag_max = echo-old_max, echo-old_min
    next_gap = earliest[2:] - old_max
    group_until = old_min.max(axis=1, keepdims=True)
    cases = len(current)*len(CHANNELS)
    return dict(
        publications=len(publications), single_losses=cases, poll_us=poll_us,
        max_wait_us=wait_us, healthy_max_gap_us=int(healthy_max)/10,
        min_feedback_slack_us=int(slack.min())/10,
        max_refresh_skew_us=int((last-current[:, :1]).max())/10,
        max_after_group_expiry_us=int((last+ttl-group_until).max())/10,
        max_after_missed_expiry_us=int((last+ttl-old_min).max())/10,
        max_receipt_minus_missed_expiry_us=int((last-old_min).max())/10,
        min_next_receipt_after_expiry_us=int(next_gap.min())/10,
        expiries_before_or_at_next_receipt=int((next_gap >= 0).sum()),
        first_refresh_to_echo_max_us=int((echo-first).max())/10,
        expiry_before_or_at_echo_for_all_waits=int((lag_min >= 0).sum()),
        expiry_before_or_at_echo_for_zero_wait=int((lag_max >= 0).sum()),
        by_missed_drive={
            name: dict(echo_minus_expiry_min_us=int(lag_min[:, i].min())/10,
                       echo_minus_expiry_max_us=int(lag_max[:, i].max())/10,
                       expiry_before_or_at_echo_for_all_waits=int((lag_min[:, i] >= 0).sum()))
            for i, name in enumerate(CHANNELS)})


def compare(data, *, poll_us=2250, wait_us=683):
    """Use only actual successful C publications, without injecting a C fault."""
    reports, until = timeline(data)
    publications = []

    def collect(at, frame, accepted):
        expiry = min(frame.now+PERIOD_US, accepted+LEASE_US)
        publications.append(Publication(frame.now, at, expiry, frame.imu_time,
                                        frame.encoder_time))

    status = replay(reports, until, on_read=True, compute_us=800,
                    poll_offset_us=poll_us, on_publish=collect)
    if status['first_lock']:
        raise ValueError('Controller lock invalidates the healthy baseline')
    return bounds(publications, poll_us=poll_us, wait_us=wait_us)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    parser.add_argument('--poll-us', type=int, default=2250)
    parser.add_argument('--wait-us', type=int, default=683)
    args = parser.parse_args()
    options = dict(poll_us=args.poll_us, wait_us=args.wait_us)
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            result = compare(source, **options)
    else:
        result = compare(fixture(), **options)
    print(json.dumps(result, indent=2, allow_nan=False))
