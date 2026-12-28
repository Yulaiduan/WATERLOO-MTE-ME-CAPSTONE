"""Run python -B receiver_emulator.py [reports.npz] for an offline command test.

Input grant waits and poll offsets in µs, two virtual buses, eight drives.
Print JSON in µs. Success on the wire, application acceptance and activation
are separate events. No hardware, CAN driver or physical stopping model.
"""
import argparse
from collections import deque
from dataclasses import dataclass
import heapq
import json

import numpy as np

from command_delivery import transmit
from mock_drives import CHANNELS
from release_control import MAX_GAP_US, PERIOD_US, POLL, POLL_US, replay, timeline
from send_timing import LEASE_US, Publication, gate


@dataclass
class Receiver:
    """A neutral session arms one virtual receiver without starting a hold."""
    session: int = 0
    accepted: int = 0
    active: int = 0
    deadline: int = 0
    locked: bool = True

    def neutral(self, session):
        if not self.locked or session <= self.session:
            return False
        self.session, self.accepted, self.locked = session, 0, False
        return True

    def accept(self, session, seq):
        if self.locked or session != self.session or seq != self.accepted+1:
            return False
        self.accepted = seq
        return True

    def activate(self, now):
        if self.locked or self.accepted <= self.active:
            raise ValueError('Need a new accepted command')
        self.active = self.accepted
        self.deadline = now + 10*MAX_GAP_US
        return self.deadline

    def expire(self, now):
        if self.active and now >= self.deadline:
            self.active, self.locked = 0, True
            return True
        return False


# Ties go to watchdog expiry and feedback close before any new receipt.
EXPIRE, CLOSE, SEND, RECEIVE, APPLY, COMMIT, ECHO = range(7)
POLICIES = ('wire', 'echo', 'group')
FAULTS = ('none', 'reject', 'stale', 'old_session', 'missing', 'late')
WAITS = (400, 413, 414, 683)


def peak_window(data):
    """First longest A to B gap with a following C in the +2250 µs replay."""
    history = deque(maxlen=3)
    peak = None

    def collect(at, frame, accepted):
        nonlocal peak
        expiry = min(frame.now+PERIOD_US, accepted+LEASE_US)
        history.append(Publication(frame.now, at, expiry, frame.imu_time, frame.encoder_time))
        if len(history) == 3 and (peak is None or history[1].read-history[0].read > peak[1].read-peak[0].read):
            peak = tuple(history)

    reports, end = timeline(data)
    summary = replay(reports, end, on_read=True, compute_us=800,
                     on_publish=collect, poll_offset_us=2250)
    if summary['first_lock'] or peak is None:
        raise ValueError('Need three eligible commands and no controller lock')
    return peak


def trial(wait_us, *, policy='echo', fault='reject', target=0, poll_us=2250, window=None,
          payload_ticks=None, gate_on_apply=False):
    """Optional B application delay in 0.1 µs ticks, distinct from wire delay."""
    if policy not in POLICIES or fault not in FAULTS or poll_us not in (2000, 2250):
        raise ValueError('Unknown policy, fault or feedback offset')
    if type(target) is not int or not 0 <= target < len(CHANNELS):
        raise ValueError('Expected a drive index')
    if type(wait_us) is not int or wait_us < 0:
        raise ValueError('Expected a nonnegative integer wait')
    if type(gate_on_apply) is not bool or (gate_on_apply and payload_ticks is None):
        raise ValueError('Time gate requires the payload experiment')
    if payload_ticks is not None and (type(payload_ticks) is not int or payload_ticks < 0
                                      or policy != 'echo' or fault != 'none'):
        raise ValueError('Use a nonnegative payload delay with independent activation and no other fault')
    payload = {}
    drives = [Receiver() for _ in CHANNELS]
    for d in drives:
        d.neutral(2)
    # Absolute clock in 0.1 µs. Prior read at zero supplied A's feedback.
    if window is None:
        window = tuple(Publication(t, t+800, t+PERIOD_US, t, prev+poll_us)
                       for t, prev in ((5000, 0), (10200, 5000), (15200, 10200)))
    elif poll_us != 2250 or len(window) != 3:
        raise ValueError('Expected a three-command +2250 µs window')
    reads = tuple(p.read for p in window)
    if any(not poll_us+POLL_US < b-a <= MAX_GAP_US for a, b in zip(reads, reads[1:])):
        raise ValueError('Unexpected command spacing')
    queue = [(10*t, SEND, seq, -1) for seq, t in enumerate(reads, 1)]
    echoed = {seq: set() for seq in range(1, 4)}
    received, accepted, activated = ([0]*3 for _ in range(3))
    expires, actions = {}, []
    veto = None
    late = 0

    def activate(index):
        deadline = drives[index].activate(now)
        heapq.heappush(queue, (deadline, EXPIRE, seq, index))
        activated[seq-1] += 1
        if seq == 2:
            actions.append(now)

    while queue:
        now, kind, seq, i = heapq.heappop(queue)
        read = reads[seq-1]
        close = 10*(read+poll_us+POLL_US)
        if kind == EXPIRE:
            if drives[i].expire(now):
                expires[i] = now
        elif kind == SEND:
            if veto is not None:
                continue
            p = window[seq-1]
            batch = transmit(p, wait_us=wait_us if seq == 2 else 0)
            if batch.fault:
                raise ValueError('Sender rejected schedule: '+batch.fault)
            for j, end in enumerate(batch.ends):
                heapq.heappush(queue, (end, RECEIVE, seq, j))
                issue = fault if seq == 2 and j == target else 'none'
                # Late/missing refer to delivery of an echo to the sender.
                if issue != 'missing':
                    stamp = close+1 if issue == 'late' else 10*(read+poll_us)+POLL.finish[j]
                    heapq.heappush(queue, (stamp, ECHO, seq, j))
            heapq.heappush(queue, (batch.last, COMMIT, seq, -1))
            heapq.heappush(queue, (close, CLOSE, seq, -1))
        elif kind in (RECEIVE, APPLY):
            if kind == RECEIVE:
                received[seq-1] += 1
                if seq == 2 and i == target:
                    if fault == 'reject':
                        continue
                    if payload_ticks is not None:
                        at = now+payload_ticks
                        if at >= 10*(read+poll_us):
                            raise ValueError('Keep the payload test before polling')
                        payload.update(wire_us=(now-10*read)/10, application_us=(at-10*read)/10,
                                       previous_expiry_us=(drives[i].deadline-10*read)/10)
                        heapq.heappush(queue, (at, APPLY, seq, i))
                        continue
            else:
                # Shared time and original timestamps are hypothetical.
                why = gate(window[1], now)
                payload['age_fault'] = why
                payload['blocked_by'] = 'expiry' if drives[i].locked else why if gate_on_apply else None
                if payload['blocked_by']:
                    continue
            if drives[i].accept(2, seq):
                accepted[seq-1] += 1
                if policy != 'group':
                    activate(i)
        elif kind == COMMIT:
            # Ideal simultaneous activation has perfect local knowledge.
            if policy == 'group' and all(not d.locked and d.accepted == seq for d in drives):
                for j in range(len(drives)):
                    activate(j)
        elif kind == ECHO:
            if now >= close:
                late += 1
                continue
            tag = (drives[i].session, drives[i].accepted)
            if seq == 2 and i == target:
                if fault == 'stale':
                    tag = (2, 1)
                elif fault == 'old_session':
                    tag = (1, 2)
            if tag == (2, seq):
                echoed[seq].add(i)
            elif policy != 'wire' and veto is None:
                veto = now
        elif kind == CLOSE and policy != 'wire' and len(echoed[seq]) != len(drives) and veto is None:
            veto = now
    return dict(wait_us=wait_us, policy=policy, fault=fault, target=CHANNELS[target],
                **({'payload': payload} if payload else {}),
                received=received, accepted=accepted, activated=activated,
                matching_b_echoes=len(echoed[2]), discarded_late=late,
                inhibit_after_b_read_us=None if veto is None else (veto-10*reads[1])/10,
                last_b_activation_minus_target_expiry_us=(max(actions)-expires[target])/10
                if actions and fault == 'reject' else None,
                expiry_spread_us=(max(expires.values())-min(expires.values()))/10)


def payload_check():
    """One synthetic final-slot comparison, using the same scheduler and sender."""
    for delay in (18, 19, 1169, 1170):
        for recheck in (False, True):
            run = trial(683, target=3, fault='none', payload_ticks=delay, gate_on_apply=recheck)
            yield dict(delay_us=delay/10, recheck=recheck, activated=run['activated'],
                       **run['payload'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', nargs='?')
    path = parser.parse_args().recording
    window = None
    if path:
        with np.load(path, allow_pickle=False) as recording:
            window = peak_window(recording)
    runs = [trial(w, policy=p, fault=f, target=i, window=window)
            for w in WAITS for p in POLICIES for f in FAULTS for i in range(len(CHANNELS))]
    print(json.dumps(dict(cases=len(runs), synthetic_payload=list(payload_check()),
                          gaps_us=[5200, 5000] if not window else
                          [b.read-a.read for a, b in zip(window, window[1:])], examples=[
        r for r in runs if r['target'] == CHANNELS[0] and r['fault'] == 'reject'
        and (r['policy'] == 'echo' or r['wait_us'] == 683)]), indent=2, allow_nan=False))
