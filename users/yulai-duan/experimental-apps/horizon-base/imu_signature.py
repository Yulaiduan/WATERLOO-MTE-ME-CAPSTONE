"""Replay archived controller dispatch patterns with python -B imu_signature.py FOLDER ...

Each folder contains serial.bin and chunks.csv (host ns and bytes). Print only
aggregate counts and relative MCU ticks. This retrospective timing comparison
does not determine a physical reset, classify live data or control hardware.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from capture_trigger import screen
from restart_audit import CUTOFF, decode, field, groups, require


def assess(raw, chunks):
    """Select on controller timing alone, then compare with host gaps and tags."""
    host = screen(raw, chunks)
    f, t, _, e, _, _ = decode(raw)
    read = field(f, 12) + sum(field(f, k, 2) for k in (16, 18, 20))
    due, dispatch, decision, selected, done = (field(t, k) for k in (8, 12, 16, 26, 30))
    require((due <= dispatch) & (dispatch <= decision) & (decision <= done),
            'Unexpected controller clock order')
    timeout = t[:, 3] == 1
    runs = groups(timeout)
    delayed = timeout & (dispatch-due >= CUTOFF) & (decision == dispatch)
    waited = timeout & (dispatch-due < CUTOFF) & (decision > dispatch) & ((t[:, 2] & 2) != 0)
    # Count each unbroken timeout episode once, even if several bursts qualify.
    # Score a range of minimum lengths to expose the dependence on that choice.
    sensitivity = {str(n): 0 for n in range(2, 6)}
    chosen = []
    for left, right in runs:
        best = None
        for start, stop in groups(delayed[left:right]):
            a, b = left+start, left+stop
            if b == right or not waited[b] or not np.all(selected[a:b+1] == selected[a]):
                continue
            # The held timestamp must actually be the last complete read.
            i = int(np.searchsorted(read, due[a], side='right'))-1
            if i < 0 or read[i] != selected[a] or (i+1 < len(read) and read[i+1] <= decision[b]):
                continue
            if best is None or b-a > best[0]:
                best = b-a, b, i
        if best is None:
            continue
        length, b, i = best
        for key in sensitivity:
            sensitivity[key] += int(length >= int(key))
        if length >= 3:
            chosen.append((left, right, length, b, i))

    # Pulse labels and host timestamps were not used to choose the bursts.
    pulses = field(e[e[:, 2] == 1], 8)
    observations = []
    for left, right, length, b, i in chosen:
        triggers = [h for h in host['triggers'] if left <= h['status_index'] < right]
        observations.append(dict(
            episode_timeouts=right-left, cutoff_dispatches=length,
            following_wait_ticks=int(decision[b]-dispatch[b]),
            held_read_to_decision_ticks=int(decision[b]-read[i]),
            pulse_tags=int(((pulses > read[i]) & (pulses <= decision[b])).sum()),
            host_triggers=len(triggers),
            full_host_window=any(h['complete'] for h in triggers),
            later_read_observed=i+1 < len(read)))
    return dict(statuses=len(t), timeout_episodes=len(runs),
                at_least_five_timeouts=sum(b-a >= 5 for a, b in runs),
                host_silence_triggers=len(host['triggers']), host_stream_gaps=host['link_gaps'],
                tagged_pulses=len(pulses), matches_by_minimum_length=sensitivity,
                matches=observations)


def summarize(folders):
    results = []
    for folder in folders:
        chunks = np.loadtxt(folder/'chunks.csv', dtype=np.int64, delimiter=',', ndmin=2)
        results.append(assess((folder/'serial.bin').read_bytes(), chunks))
    return dict(captures=results, total_episodes=sum(x['timeout_episodes'] for x in results),
                long_episodes=sum(x['at_least_five_timeouts'] for x in results),
                matched_episodes=sum(len(x['matches']) for x in results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', nargs='+', type=Path)
    print(json.dumps(summarize(parser.parse_args().folders), indent=2, allow_nan=False))
