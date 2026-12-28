"""Replay a host-side IMU silence trigger with python -B capture_trigger.py FOLDER ...

Inputs are archived serial.bin and chunks.csv (host ns, byte count). JSON gives
trigger times in ms, frame counts and capture coverage. No device access,
continuous-time interrupt, hardware reset classification or voltage measurement.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from restart_audit import PERIOD, WIDTH, decode, field, require


MS = 1_000_000
SILENCE = 10*MS
PRE, POST = 1000*MS, 3000*MS


def screen(raw, chunks):
    """Use the chunk containing each final frame byte. Tied IMU arrivals win."""
    f, t, s, e, start, tail = decode(raw)
    boot = field(s, 8)
    require((boot == boot[0]) & (field(t, 8) == boot + PERIOD*field(t, 4)),
            'Discontinuous controller schedule')
    require((t[:, 3] <= 3) & ((t[:, 2] & 1) == (t[:, 3] == 0)), 'Invalid decision')
    a = np.asarray(chunks)
    require(a.ndim == 2 and a.shape[1] == 2 and len(a) and a.dtype.kind == 'i',
            'Expected integer timestamp and count columns')
    ns, sizes = a.T.astype(np.int64)
    require(np.all(ns >= 0) and np.all(np.diff(ns) >= 0), 'Nonmonotonic host clock')
    require((sizes > 0) & (sizes <= len(raw)), 'Invalid chunk size')
    ends = np.cumsum(sizes)
    require(ends[-1] == len(raw), 'Incomplete byte timeline')
    kinds = np.frombuffer(raw, dtype=np.uint8, offset=start,
                          count=len(raw)-start-tail).reshape(-1, WIDTH)[:, 1]
    offsets = start + WIDTH*(1+np.arange(len(kinds)))
    times = ns[np.searchsorted(ends, offsets)] - ns[0]
    imu, status, events = (times[kinds == k] for k in (0x72, 0x74, 0x75))

    # Between first and last paired status only. Exclude a post-blackout
    # arrival until a subsequent record confirms the stream is live.
    live = times[((kinds == 0x72) | (kinds == 0x74))
                 & (times >= status[0]) & (times <= status[-1])]
    gaps = np.diff(live)
    gap_starts = live[:-1][gaps >= SILENCE]
    blackouts = live[1:][gaps >= SILENCE]
    last = np.searchsorted(imu, status, side='right')-1
    read = field(f, 12) + sum(field(f, k, 2) for k in (16, 18, 20))
    require(np.diff(read) > 0, 'Sensor timer discontinuity')
    timeouts = t[:, 3] == 1
    selected = field(t, 26)
    eligible = ((imu[last] >= status[0]) & (status-imu[last] >= SILENCE)
                & timeouts & (selected == read[last])
                & ~np.isin(status, blackouts))
    candidates = np.flatnonzero(eligible)
    # Latch one trigger per silent interval. Re-arm only after another IMU report.
    hits = candidates[np.diff(np.r_[-1, last[candidates]]) > 0]
    held, counts = np.unique(selected[timeouts], return_counts=True)
    per_read = dict(zip(held, counts, strict=True))
    windows = []
    for j in hits:
        when, i = int(status[j]), int(last[j])
        lower, upper = when-PRE, when+POST
        lo, hi = np.searchsorted(status, [lower, upper])
        # A gap can straddle a window boundary even if resumption is outside it.
        interruptions = int(np.searchsorted(gap_starts, upper) -
                            np.searchsorted(blackouts, lower, side='right'))
        spans = bool(status[0] <= lower and status[-1] >= upper)
        pulse = (e[:, 2] == 1) & (events >= imu[i]) & (events <= when)
        resumed = int(imu[i+1]-imu[i])/MS if i+1 < len(imu) else None
        windows.append(dict(
            status_index=int(j), trigger_ms=when/MS, age_ms=(when-int(imu[i]))/MS,
            tagged_pulses=int(pulse.sum()), imu_gap_ms=resumed,
            pre_ms=min(PRE, when-int(status[0]))/MS,
            post_ms=min(POST, int(status[-1])-when)/MS,
            spans_window=spans, window_link_gaps=interruptions,
            complete=spans and not interruptions,
            imu_reports=int(np.searchsorted(imu, upper)-np.searchsorted(imu, lower)),
            status_records=int(hi-lo), window_timeouts=int(timeouts[lo:hi].sum()),
            held_read_timeouts=int(per_read[read[i]])))
    return dict(reports=len(f), statuses=len(s), link_gaps=len(blackouts),
                max_live_gap_ms=int(gaps.max(initial=0))/MS,
                ignored_tail_bytes=tail, triggers=windows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', nargs='+', type=Path)
    items = []
    for folder in parser.parse_args().folders:
        chunks = np.loadtxt(folder/'chunks.csv', delimiter=',', dtype=np.int64, ndmin=2)
        items.append(screen((folder/'serial.bin').read_bytes(), chunks))
    print(json.dumps(items, indent=2, allow_nan=False))
