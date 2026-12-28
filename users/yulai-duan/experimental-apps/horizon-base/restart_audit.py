"""Offline diagnostic for 42-byte bench recordings. Run python -B restart_audit.py --help.

Reads local serial.bin captures, prints aggregate JSON in MCU ticks and degrees/s.
Compares foreground controller dispatch timing with tagged startup transfers.
No device access. A matching timing pattern cannot determine a physical reset cause.
"""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path

import numpy as np


PERIOD = 5015
CUTOFF = 3912
WIDTH = 42


def require(condition, message):
    if not np.all(condition):
        raise ValueError(message)


def field(rows, offset, size=4):
    return rows[:, offset:offset + size].copy().view(f'<u{size}').ravel().astype(np.int64)


def decode(data):
    """Accept cropped first/last records. Never resynchronize across damaged data."""
    start = data.find(b'\xa7\x72')
    require(0 <= start < WIDTH, 'Expected a sensor record at the capture boundary')
    end = len(data) - (len(data) - start) % WIDTH
    for k in range(start, end, WIDTH):
        block = data[k:k + WIDTH]
        if crc_hqx(block[:40], 0xffff) != int.from_bytes(block[40:], 'little'):
            raise ValueError(f'Bad CRC at byte {k}')
    records = np.frombuffer(data[start:end], np.uint8).reshape(-1, WIDTH)
    require(len(records) > 0, 'Empty capture')
    kinds = records[:, 1]
    require((records[:, 0] == 0xa7) & (kinds >= 0x72) & (kinds <= 0x75), 'Unknown record')
    f, t, s, e = (records[kinds == kind] for kind in range(0x72, 0x76))
    require(len(f) >= 2 and len(t) > 0 and len(t) == len(s), 'Incomplete capture')
    require(np.flatnonzero(kinds == 0x73) + 1 == np.flatnonzero(kinds == 0x74),
            'Unpaired decision and status')
    require((field(t, 4) == np.arange(len(t))) & (field(t, 4) == field(s, 4)),
            'Missing decision or status')
    require((f[:, 11] == 42) & (f[:, 3] == 0x84) & (f[:, 26] == 32)
            & (field(f, 28, 2) == 5000), 'Unsupported sensor profile')
    require(np.diff(field(f, 30, 2)) % 65536 == 1, 'Lost report')
    require((field(s, 34, 2) == 0) & (field(s, 18, 2) + field(s, 20, 2) == field(s, 38, 2)),
            'Receive error or invalid goal counts')
    require(np.diff(field(s, 18, 2)) >= 0, 'Accepted count decreased')
    return f, t, s, e, start, len(data) - end


def groups(mask):
    """Indices of contiguous true intervals as half-open pairs."""
    edges = np.flatnonzero(np.diff(np.r_[0, mask, 0]))
    return [(int(a), int(b)) for a, b in edges.reshape(-1, 2)]


def audit(data):
    """Summarize a single short capture. Reject timer wrap or inconsistent pairing."""
    f, t, s, e, prefix, suffix = decode(data)
    due = field(t, 8)
    dispatch = field(t, 12)
    lag = dispatch - due
    done = field(t, 30)
    require(np.diff(due) == PERIOD, 'Invalid schedule or timer wrap')
    require((lag >= 0) & (dispatch <= field(t, 16)) & (field(t, 16) <= done),
            'Invalid dispatch times')
    require((t[:, 3] <= 3) & ((t[:, 2] & 1) == (t[:, 3] == 0)), 'Bad decision flags')
    require((t[:, 3] == 0) | ((field(t, 34) == 0) & (field(s, 30) == 0) & (s[:, 37] == 0)),
            'Output during veto')
    edge = field(f, 12)
    read = edge + field(f, 16, 2) + field(f, 18, 2) + field(f, 20, 2)
    require((np.diff(edge) > 0) & (np.diff(read) > 0), 'Invalid sensor times or timer wrap')
    gyro = f[:, 4:10].copy().view('<i2').astype(float)
    rate = np.degrees(np.linalg.norm(gyro, axis=1) / 1024)
    summary = dict(reports=len(f), decisions=len(t), prefix_bytes=prefix, trailing_bytes=suffix,
                   deadline_misses=int(np.sum(done - due >= PERIOD)),
                   dispatch_max_ticks=int(lag.max()), peak_deg_s=float(rate.max()),
                   max_edge_gap_ticks=int(np.diff(edge).max()),
                   packet_jumps=int(np.count_nonzero(np.diff(f[:, 10].astype(int)) % 256 != 1)),
                   event_count=len(e), bursts=[])
    # The interrupted trace ends before telemetry resumes. A last observed
    # decision only bounds the silent period from below.
    silent = np.flatnonzero(due > read[-1])
    if len(silent) and done[-1] - read[-1] > 2 * PERIOD:
        if t[silent[0], 3] == 0:  # Last read may be consumed at the next release.
            silent = silent[1:]
        require(len(silent) > 0, 'No timeout after loss')
        require((field(t[silent], 26) == read[-1]) & (t[silent, 3] == 1),
                'Unexpected decision after sensor loss')
        require(silent[0] > 0, 'No preceding controller state')
        accepted = field(s, 18, 2)
        summary['terminal'] = dict(
            observed_ticks=int(done[-1] - read[-1]), timeouts=len(silent),
            further_goals=int(accepted[-1] - accepted[silent[0] - 1]))
    if np.any(s[:, 2] & 0xfe):
        summary['monitor'] = dict(
            self_check_cycles=int(np.count_nonzero((s[:, 2] & 0x18) == 0x18)),
            reset_pin_flags=int(np.count_nonzero(t[:, 2] & 0x70)),
            mcu_supply_flags=int(np.count_nonzero((t[:, 2] & 0x80) | (s[:, 2] & 6))),
            code_changes=int(np.count_nonzero(np.diff(s[:, 2] >> 5))))
    for a, b in groups(lag >= CUTOFF):
        require(a > 0 and b < len(t), 'Cropped dispatch burst')
        last = int(np.searchsorted(read, due[a], side='right')) - 1
        require(last >= 1, 'Missing sensor history')
        anchor = int(read[last])
        tail = int(dispatch[b])
        require((t[a:b + 1, 3] == 1) & (field(t[a:b + 1], 26) == anchor),
                'Delayed service unrelated to a silent input')
        require(last + 1 == len(f) or read[last + 1] > tail, 'Sensor resumed during burst')
        recent = rate[max(0, last - 199):last + 1]
        burst = dict(index=a, delayed_decisions=b - a, tail_lag_ticks=int(lag[b]),
                     tail_after_read_ticks=tail - anchor,
                     tail_waited=bool(t[b, 2] & 2),
                     preceding_reports=len(recent), nonzero_gyro=int(np.count_nonzero(recent)),
                     recent_peak_deg_s=float(recent.max()),
                     peak_lead_ticks=anchor - int(read[last + 1 - len(recent) + recent.argmax()])
                     if recent.max() > 0 else None,
                     next_edge_estimate_ticks=float(np.median(np.diff(edge[max(0, last - 1000):last + 1]))
                                                    + edge[last] - anchor))
        # Match a single channel-zero startup transfer covering each delayed release.
        ads = e[(e[:, 2] == 3) & (e[:, 28] == 0) & (field(e, 20, 2) == 284)
                & (field(e, 36) <= due[a]) & (field(e, 16) >= due[b - 1])]
        if len(ads):
            require(len(ads) == 1, 'Ambiguous startup transfer')
            stop = int(field(ads, 16)[0])
            begin = int(field(ads, 36)[0])
            trial = e[e[:, 3] == ads[0, 3]]
            pulse = field(trial[trial[:, 2] == 1], 8)
            release = field(trial[trial[:, 2] == 2], 8)
            reset = field(trial[(trial[:, 2] == 3) & (trial[:, 28] == 1)
                                & (trial[:, 30] == 1) & (field(trial, 20, 2) == 5)], 16)
            require(len(pulse) == len(release) == len(reset) == 1
                    and anchor < pulse[0] < release[0] < begin
                    and dispatch[b - 1] <= stop <= tail < reset[0], 'Invalid reset sequence')
            burst.update(transfer_ticks=stop - begin, tail_after_transfer_ticks=tail - stop,
                         tail_after_release_ticks=tail - int(release[0]))
        summary['bursts'].append(burst)
    summary['pulses'] = int(np.count_nonzero(e[:, 2] == 1))
    return summary


def compare(incident, controls):
    """Map observed release-to-tail durations onto the incident under a common-clock assumption."""
    bursts = incident['bursts']
    refs = controls['bursts']
    require(len(bursts) == 1 and not incident['event_count'] and len(refs) == controls['pulses'] >= 2
            and all('tail_after_release_ticks' in r for r in refs), 'Need one unmarked burst and tagged resets')
    target = bursts[0]
    require('terminal' in incident and target['index'] >= incident['decisions']
            - incident['terminal']['timeouts'], 'Burst outside terminal silence')
    require(all(b['tail_waited'] and b['delayed_decisions'] >= 2 for b in [target, *refs]),
            'Expected a waited timeout following consecutive cutoff dispatches')
    estimates = [target['tail_after_read_ticks'] - r['tail_after_release_ticks'] for r in refs]
    return dict(release_equivalent_ticks=estimates,
                inside_estimated_report_interval=[0 <= x < target['next_edge_estimate_ticks'] for x in estimates])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('incident', type=Path, help='Unmarked interrupted capture')
    parser.add_argument('resets', type=Path, help='Tagged deliberate reset comparison')
    parser.add_argument('other', nargs='*', type=Path, help='Optional matched comparison captures')
    args = parser.parse_args()
    incident = audit(args.incident.read_bytes())
    controls = audit(args.resets.read_bytes())
    print(json.dumps(dict(incident=incident, resets=controls, comparison=compare(incident, controls),
                          other=[audit(p.read_bytes()) for p in args.other]), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
