"""Compare periodic and read-triggered C control, offline only.

Run python -B release_control.py [reports.npz] [--compute-us 800].
Inputs match report_clock (timer counts, us/count, Q14 xyzw and Q10 rad/s)
with optional exclusion tags. JSON summarizes ages and gaps in microseconds.
Commands, eight encoders, support and timer events are synthetic. No board,
actuators, measured execution time or physical sample-age guarantee.
"""
import argparse
from collections import Counter
from dataclasses import replace
import heapq
import json
import math
from pathlib import Path

import numpy as np

from bridge import LOCKED, MODES, READY, REASONS, RIDE, RUN, Sample, command
from bus_timing import schedule
from imu_selector import Report, Selector
from mock_drives import MASK, MockDrives
from report_clock import fixture
from supervisor import Supervisor

PERIOD_US = 5000
MAX_GAP_US = 6000
POLL_US = 2000
GOAL_US = 40000
POLL = schedule(budget_us=POLL_US)
LATE_POLL = schedule(budget_us=POLL_US, turnaround_us=(100,)*7 + (800,))
FAULTS = ('late_drive', 'drive_fault', 'stale_encoder', 'stale_imu', 'abandon')


def timeline(data):
    """Keep visibility separate from the end of the observation window."""
    end = np.asarray(data['end'])
    scale = np.asarray(data['scale'])
    if (end.ndim != 1 or end.size < 2 or end.dtype.kind != 'i'
            or np.any(end[1:] <= end[:-1]) or scale.shape != ()
            or scale.dtype.kind not in 'iuf' or not 0 < float(scale) < math.inf):
        raise ValueError('Expected increasing signed timer counts and positive us/count')
    n = len(end)
    arrays = []
    for key, shape, lo, hi in [('count', (n,), 0, 65535), ('packet', (n,), 0, 255),
                               ('q14', (n, 4), -32768, 32767), ('g10', (n, 3), -32768, 32767),
                               ('tag', (n,), 0, 255)]:
        a = np.asarray(data[key]) if key in data else None
        if a is None and key == 'tag':
            a = np.zeros(n, dtype=int)
        if (a is None or a.shape != shape or a.dtype.kind not in 'iu'
                or np.any(a < lo) or np.any(a > hi)):
            raise ValueError(f'Invalid {key} array')
        arrays.append(a)
    count, packet, q, gyro, tag = arrays
    origin, scale = int(end[0]), float(scale)
    if (int(end[-1]) - origin)*scale >= 2**31:
        raise ValueError('Use a recording shorter than half the uint32 timer range')
    reports = []
    for i, raw in enumerate(end):
        # Subtract in native counts first. Dispatch on the first whole us at
        # or after completion. Round the capture toward the past for age.
        elapsed = (int(raw) - origin)*scale
        ready = math.ceil(elapsed)
        if not tag[i]:
            if reports and ready <= reports[-1][0]:
                raise ValueError('Read completions indistinguishable at 1 us resolution')
            reports.append((ready, Report(math.floor(elapsed), int(count[i]), int(packet[i]),
                                          1, tuple(q[i]), tuple(gyro[i]))))
    return reports, ready


class _ReadSupervisor(Supervisor):
    """Host experiment only. Change the release phase, never the C vetoes."""

    def begin(self, sample, goal=None, *, now_us):
        # Process elapsed deadlines on the OLD clock before rephasing. An
        # unfinished job must reach the ordinary overlap check unchanged.
        self.watchdog(now_us)
        if not self._s.pending:
            self._s.scheduler.next_us = now_us & MASK
        return super().begin(sample, goal, now_us=now_us)


def feedback(drives, index, now, supported, fault, *, poll_end=None):
    """Last closed 2 ms window. A planned sweep must close before use."""
    end = now - now % POLL_US if poll_end is None else poll_end
    if end > now or (poll_end is not None and not index):
        return drives.step(Sample(now=now, encoder_id=index, supported=int(supported)), ())
    obs = Sample(now=end, encoder_id=index, encoder_time=end,
                 encoders_ok=1, supported=int(supported))
    obs.q[:] = (RIDE,)*4
    sweep = LATE_POLL if fault == 'late_drive' else POLL
    frames = list(sweep.frames(drives, obs))
    if fault == 'drive_fault':
        frames[0] = replace(frames[0], fault=True)
    elif fault == 'stale_encoder':
        frames[0] = replace(frames[0], stamp_us=(now-4201) & MASK)
    obs.now = now
    return drives.step(obs, frames)


def goal_at(now, previous, rearm_us):
    """Consume at most the latest scripted command. Never rearm on recovery."""
    second = rearm_us is not None and now >= rearm_us
    first = rearm_us if second else GOAL_US
    if now < first:
        return None
    seq = 1 + (now-first)//GOAL_US
    issued = first + (seq-1)*GOAL_US
    if previous >= issued:
        return None
    return command(issued, seq, v=0. if seq == 1 else .2, session=2 if second else 1)


def replay(reports, end_us, *, on_read, compute_us=800, supported=True,
           rearm_us=None, fault=None, fault_us=120000, on_publish=None, poll_offset_us=None):
    """Run one policy. An injected fault affects the first release at/after fault_us."""
    if poll_offset_us is not None and (not on_read or type(poll_offset_us) is not int
                                       or not POLL_US <= poll_offset_us <= MAX_GAP_US-POLL_US):
        raise ValueError('Choose a read-triggered offset with space for commands and polling')
    if (type(compute_us) is not int or not 0 <= compute_us <= PERIOD_US
            or (rearm_us is not None and (type(rearm_us) is not int or rearm_us <= GOAL_US))
            or (fault is not None and fault not in FAULTS)
            or type(fault_us) is not int or fault_us < 0 or type(supported) is not bool):
        raise ValueError('Check compute time, support, rearm time and fault settings')
    releases = [r[0] for r in reports] if on_read else range(0, end_us+1, PERIOD_US)
    control = _ReadSupervisor() if on_read else Supervisor()
    selector, drives = Selector(), MockDrives()
    counts = Counter()
    locks = Counter()
    pending = []
    ticket = 0
    first_lock = None
    first_valid = last_valid = None
    min_gap = max_gap = None
    withdrawal = longest_pause = None
    max_imu_age = max_encoder_age = None
    last_release = releases[-1] if releases else None
    tail = {}

    def note_lock(was_active, now, source):
        nonlocal first_lock
        if was_active and control.state.mode == LOCKED:
            reason = REASONS[control.state.reason]
            if source == 'timer' and now > end_us:
                return  # The deliberately appended controller silence is separate.
            locks[reason] += 1
            if first_lock is None:
                first_lock = dict(at_us=now, source=source, reason=reason)

    def drain(until):
        # Timer events (zero ticket) win ties with computation finishes.
        # Already scheduled timers continue even without another IMU report.
        nonlocal ticket, first_valid, last_valid, min_gap, max_gap, max_imu_age, max_encoder_age
        nonlocal withdrawal, longest_pause
        while pending and pending[0][0] <= until:
            at, job, frame = heapq.heappop(pending)
            active = control.state.mode in (READY, RUN)
            if not job:
                was_valid = control.published.valid
                d = control.watchdog(at)
                note_lock(active, at, 'timer')
                if d.mode == LOCKED:
                    ticket = 0
                withdrew = bool(was_valid and not d.valid)
                if withdrew and at < until < math.inf:
                    counts['timer_withdrawals'] += 1
                    withdrawal = (at, control.state.session)
                if at-last_release in (PERIOD_US, MAX_GAP_US+1):
                    tail[at-last_release] = dict(valid=bool(d.valid), mode=MODES[d.mode],
                                                 reason=REASONS[d.reason], withdrew=withdrew)
                continue
            if job != ticket:
                continue  # Overlap or timer already cancelled this calculation.
            d = control.finish(job, at)
            note_lock(active, at, 'finish')
            if not d.valid:
                continue
            counts['valid'] += 1
            if on_publish is not None:
                on_publish(at, Sample.from_buffer_copy(frame), control.state.accepted)
            if withdrawal is not None:
                cleared, session = withdrawal
                if control.state.session == session:
                    counts['temporary'] += 1
                    longest_pause = max(longest_pause or 0, at-cleared)
                withdrawal = None
            imu, enc = (at-frame.imu_time) & MASK, (at-frame.encoder_time) & MASK
            if imu > 2000 or enc > 5000:
                raise RuntimeError('C supervisor published stale feedback')
            max_imu_age = max(max_imu_age or 0, imu)
            max_encoder_age = max(max_encoder_age or 0, enc)
            if first_valid is None:
                first_valid = at
            else:
                gap = at-last_valid
                min_gap = min(min_gap or gap, gap)
                max_gap = max(max_gap or gap, gap)
                counts['gap_outside'] += int(not 4000 <= gap <= MAX_GAP_US)
            last_valid = at

    j, previous = 0, -1
    for index, now in enumerate(releases):
        drain(now)
        while j < len(reports) and reports[j][0] <= now:
            selector.push(reports[j][1])
            j += 1
        cause = fault if previous < fault_us <= now else None
        # Optional timing experiment reserves at least 2 ms after each read
        # for commands, then polls for the next read. No boot-time history.
        poll_end = None if poll_offset_us is None else previous + poll_offset_us + POLL_US
        frame = selector.take(feedback(drives, index, now, supported, cause, poll_end=poll_end))
        work = 2001 if cause == 'stale_imu' else compute_us
        # Eligibility is evaluated for every release, even while locked.
        counts['bad_spacing'] += int(index > 0 and not 4000 <= now-previous <= MAX_GAP_US)
        counts['bad_selector'] += int(not frame.imu_ok)
        counts['bad_batch'] += int(not frame.encoders_ok)
        counts['imu_expiry'] += int(frame.imu_ok and ((now+work-frame.imu_time) & MASK) > 2000)
        counts['encoder_expiry'] += int(frame.encoders_ok and ((now+work-frame.encoder_time) & MASK) > 5000)
        goal = goal_at(now, previous, rearm_us)
        active = control.state.mode in (READY, RUN)
        ticket = control.begin(frame, goal, now_us=now)
        note_lock(active, now, 'dispatch')
        if ticket and cause != 'abandon':
            heapq.heappush(pending, (now+work, ticket, frame))
        for delay in (PERIOD_US, MAX_GAP_US+1):
            heapq.heappush(pending, (now+delay, 0, None))
        previous = now
    drain(math.inf)
    # The recording may end between periodic releases. Audit continuity of
    # those remaining reports too, without inventing another control tick.
    for _, report in reports[j:]:
        selector.push(report)
    return dict(releases=len(releases), stream_faults=selector.stats.faults,
                superseded=selector.stats.superseded, unusable_imu=counts['bad_selector'],
                bad_drive_batches=counts['bad_batch'], fresh_imu_would_expire=counts['imu_expiry'],
                fresh_encoder_would_expire=counts['encoder_expiry'],
                valid_publications=counts['valid'], first_valid_us=first_valid, last_valid_us=last_valid,
                max_published_imu_age_us=max_imu_age, max_published_encoder_age_us=max_encoder_age,
                min_publish_gap_us=min_gap, max_publish_gap_us=max_gap,
                publish_gaps_outside_4_to_6ms=counts['gap_outside'],
                release_gaps_outside_4_to_6ms=counts['bad_spacing'],
                early_timer_withdrawals=counts['timer_withdrawals'],
                temporary_withdrawals=counts['temporary'], max_temporary_pause_us=longest_pause,
                session_locks=dict(locks), first_lock=first_lock, silence_after_last_release_us=tail)


def compare(data, **options):
    reports, end_us = timeline(data)
    return dict(visible_reports=len(reports), window_us=end_us, compute_us=options.get('compute_us', 800),
                goals='synthetic 25 Hz neutral then hold, log only',
                feedback='synthetic 8-channel, independent 2 ms polling windows',
                support='provisional assumed' if options.get('supported', True) else 'unknown',
                rearm_us=options.get('rearm_us'), fault=options.get('fault'),
                fault_us=options.get('fault_us', 120000) if options.get('fault') else None,
                periodic=replay(reports, end_us, on_read=False, **options),
                read_completion=replay(reports, end_us, on_read=True, **options))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    parser.add_argument('--compute-us', type=int, default=800)
    parser.add_argument('--rearm-us', type=int)
    parser.add_argument('--unknown-support', action='store_true')
    parser.add_argument('--fault', choices=FAULTS)
    args = parser.parse_args()
    inputs = dict(compute_us=args.compute_us, rearm_us=args.rearm_us,
                  supported=not args.unknown_support, fault=args.fault)
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            result = compare(source, **inputs)
    else:
        result = compare(fixture(), **inputs)
    print(json.dumps(result, indent=2, allow_nan=False))
