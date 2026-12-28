"""python -B report_clock.py [reports.npz] screens read-triggered control offline.
Consume Q14 xyzw, Q10 rad/s at each read completion. MCU time is in us after
scaling local timer counts. No encoders, support, goals, watchdog or motor I/O.
This checks direct C input eligibility only, separate from fixed-rate F2.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from bridge import Loop, REASONS, Sample, compile_host
from imu_selector import Report, Selector


def screen(data):
    fields = ['end','count','packet','q14','g10']
    end, count, packet, q, gyro = (np.asarray(data[k]) for k in fields)
    scale = float(data['scale'])
    n = len(end)
    if (n < 2 or end.shape != (n,) or end.dtype.kind != 'i' or
            not np.isfinite(scale) or scale <= 0 or not np.all(np.diff(end) > 0)):
        raise ValueError('Expected increasing timer counts and a positive conversion')
    for array, shape, lo, hi in [(q, (n,4), -32768, 32767), (gyro, (n,3), -32768, 32767),
                                 (count, (n,), 0, 65535), (packet, (n,), 0, 255)]:
        if (array.shape != shape or array.dtype.kind not in 'iu'
                or np.any(array < lo) or np.any(array > hi)):
            raise ValueError('Malformed report array')

    raw = Selector()
    loop = Loop(compile_host())
    reasons = Counter()
    for i in range(n):
        now = round(int(end[i])*scale)
        raw.push(Report(now, int(count[i]), int(packet[i]), 1, tuple(q[i]), tuple(gyro[i])))
        frame = raw.take(Sample(now=now))
        decision = loop.step(frame)
        if decision.valid or decision.accepted:
            raise RuntimeError('IMU-only input must never create a request')
        reasons[REASONS[decision.reason]] += 1
    return dict(samples=n, stream_faults=raw.stats.faults, reasons=dict(reasons),
                valid_requests=0)


def fixture(n=4000):
    idx = np.arange(n)
    return dict(end=np.rint(idx*1e6/200.24).astype(np.int64), scale=1.,
                count=idx % 65536, packet=idx % 256,
                q14=np.tile([0,0,0,16384], (n,1)), g10=np.zeros((n,3), dtype=int))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, nargs='?')
    args = parser.parse_args()
    if args.recording:
        with np.load(args.recording, allow_pickle=False) as source:
            report = screen(source)
    else:
        report = screen(fixture())
    print(json.dumps(report, indent=2))
