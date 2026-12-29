"""Run python -B goal_timing.py FOLDER ... on archived motor-off UART captures.

Combine serial.bin (42-byte frames), chunks.csv (host ns, bytes) and goals.jsonl
(host ns, wire hex). Print aggregate counts, MCU ticks and relative times as JSON.
Bounds assume a minimum host ns per MCU tick. They cannot distinguish delivery
from parsing delays, identify the IMU fault or verify a drive. No device access.
"""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import struct

import numpy as np

from restart_audit import CUTOFF, PERIOD, WIDTH, decode, field, require


WIRE = struct.Struct('<2sBBIIIHbBH')
MS = 1_000_000


def limits(attempt, accepted, finish, receipt, floor_ns):
    """Bound attempt-to-accept in host ns, with one tick of quantization slack."""
    if type(floor_ns) is not int or not 1 <= floor_ns <= 2000:
        raise ValueError('Expected a positive minimum tick duration up to 2000 ns')
    require(np.diff(attempt) > 0, 'Nonmonotonic sends')
    require((accepted <= finish) & (attempt <= receipt), 'Noncausal acknowledgement')
    require(np.diff(accepted) > 0, 'Nonmonotonic acceptances')
    # Previous acceptance follows the previous send attempt, even if delayed.
    lower = np.r_[0, np.maximum(0, (np.diff(accepted)-1)*floor_ns - np.diff(attempt))]
    # The status cannot reach the host before the corresponding decision finishes.
    upper = receipt-attempt-np.maximum(0, finish-accepted-1)*floor_ns
    require(lower <= upper, 'Incompatible clock floor or inconsistent records')
    return lower, upper


def status_clock(raw, chunks, prefix, suffix):
    """A status arrives with its last byte, even across multiple host reads."""
    a = np.asarray(chunks)
    require(a.ndim == 2 and a.shape[1] == 2 and len(a) and a.dtype.kind == 'i',
            'Expected integer time and size pairs')
    ns, sizes = a.T.astype(np.int64)
    require((ns >= 0) & (sizes > 0) & (sizes <= len(raw)), 'Bad host chunk')
    require(np.diff(ns) >= 0, 'Decreasing arrival times')
    ends = np.cumsum(sizes)
    require(ends[-1] == len(raw), 'Host byte count mismatch')
    kinds = np.frombuffer(raw, np.uint8, count=len(raw)-prefix-suffix,
                          offset=prefix).reshape(-1, WIDTH)[:, 1]
    return ns[np.searchsorted(ends, prefix+WIDTH*(1+np.flatnonzero(kinds == 0x74)))]


def match(s, t, host, log):
    """Require one status transition per logged send, including planned rejections."""
    require(all(r['event'] in ('start', 'stop', 'send', 'skip') for r in log),
            'Unexpected publisher event')
    rows = [r for r in log if r['event'] == 'send']
    count = field(s, 38, 2)
    inc = np.diff(count, prepend=0)
    ack = np.flatnonzero(inc)
    require(len(rows) == len(ack) > 0 and ack[0] > 0 and np.all(inc[ack] == 1),
            'Send count or receipt order mismatch')
    at = field(s, 26)
    accepted = field(s, 18, 2)
    session, seq = field(s, 12), field(s, 16, 2)
    value = s[:, 36].view(np.int8)
    changed = np.diff(accepted, prepend=0)
    require((changed == ((inc == 1) & (s[:, 3] == 1))), 'Acceptance count mismatch')
    for v in (at, session, seq, value):
        require(np.diff(v, prepend=0)[changed == 0] == 0, 'Unsolicited goal change')
    boot, done, decide = int(field(s, 8)[0]), field(t, 30), field(t, 16)
    good = []
    previous = -1
    for r, j in zip(rows, ack):
        i, start, written = r['index'], r['ns'], r['written_ns']
        if not (all(type(x) is int for x in (i, start, written, r['host_ns']))
                and 0 <= i < j and r['host_ns'] == host[i] <= start <= written
                and previous <= start and start <= host[j]):
            raise ValueError('Invalid source index or host clock')
        previous = written
        wire = bytes.fromhex(r['wire'])
        if len(wire) != WIRE.size or int(s[j, 3]) != r['expected_result']:
            raise ValueError('Unexpected goal length or result')
        if not changed[j]:
            if not 2 <= s[j, 3] <= 6:
                raise ValueError('Unknown rejection')
            continue
        magic, config, mode, token, sid, echo, number, val, ttl, crc = WIRE.unpack(wire)
        if not (magic == b'\xb6\x49' and config == 42 and mode in (1, 2) and ttl == 20
                and crc == crc_hqx(wire[:-2], 0xffff) and token == boot
                and echo == i and j-i <= 16 and sid == session[j] and number == seq[j]
                and val == value[j] and abs(val) <= 8 and done[j-1] <= at[j] <= decide[j]):
            raise ValueError('Accepted goal disagrees with wire or MCU time')
        good.append((i, start, written, int(j)))
    require(len(good) >= 2, 'Need two accepted goals')
    return np.asarray(good, dtype=np.int64).T


def study(raw, chunks, log, floor_ns=980):
    _, t, s, _, prefix, suffix = decode(raw)
    host = status_clock(raw, chunks, prefix, suffix)
    boot = field(s, 8)
    due, dispatch, decision, done = (field(t, k) for k in (8, 12, 16, 30))
    require((boot == boot[0]) & (due == boot+PERIOD*field(t, 4)) &
            (due <= dispatch) & (dispatch <= decision) & (decision <= done) &
            (done < due+PERIOD), 'Unexpected controller clock')
    require((t[:, 3] == 0) | ((field(t, 34) == 0) & (field(s, 30) == 0) & (s[:, 37] == 0)),
            'Output during veto')
    source, start, written, ack = match(s, t, host, log)
    at = field(s, 26)[ack]
    low, high = limits(start, at, done[ack], host[ack], floor_ns)
    rows = []
    for k in np.flatnonzero(high > 10*MS):
        i, j = int(source[k]), int(ack[k])
        delta = int(written[k]-start[k])
        rows.append(dict(
            source=i, receipt=j, intervening_statuses=j-i-1,
            after_cutoff_at_source=bool(dispatch[i]-due[i] >= CUTOFF),
            source_to_write_return_ns=int(written[k]-host[i]),
            write_return_to_receipt_ns=int(host[j]-written[k]),
            previous_attempt_gap_ns=int(start[k]-start[k-1]) if k else None,
            previous_acceptance_gap_ticks=int(at[k]-at[k-1]) if k else None,
            attempt_to_accept_ns=[int(low[k]), int(high[k])],
            write_return_to_accept_ns=[int(low[k])-delta, int(high[k])-delta],
            acceptance_to_dispatch_ticks=int(dispatch[j]-at[k]),
            acceptance_to_finish_ticks=int(done[j]-at[k]),
            held_read=bool(np.all(field(t[i:j+1], 26) == field(t[i:i+1], 26)[0])),
            all_timeouts=bool(np.all(t[i:j+1, 3] == 1))))
    other = high[high <= 10*MS]
    return dict(min_tick_ns=floor_ns, accepted=len(ack), rejected=int(field(s, 20, 2)[-1]),
                mean_ns_per_tick_estimate=float((host[-1]-host[0])/(done[-1]-done[0])),
                sources_at_or_after_cutoff=int(np.sum(dispatch[source]-due[source] >= CUTOFF)),
                over_10ms=int(np.sum(low > 10*MS)), possible_over_10ms=rows,
                remaining_max_upper_ns=int(other.max()) if len(other) else None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', nargs='+', type=Path)
    parser.add_argument('--min-tick-ns', type=int, default=980)
    args = parser.parse_args()
    results = []
    for folder in args.folders:
        chunks = np.loadtxt(folder/'chunks.csv', delimiter=',', dtype=np.int64, ndmin=2)
        log = [json.loads(row) for row in (folder/'goals.jsonl').read_text().splitlines()]
        results.append(study((folder/'serial.bin').read_bytes(), chunks, log, args.min_tick_ns))
    print(json.dumps(results, indent=2, allow_nan=False))
