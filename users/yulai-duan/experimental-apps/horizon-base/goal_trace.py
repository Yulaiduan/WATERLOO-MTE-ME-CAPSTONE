"""Run python -B goal_trace.py FROZEN.bin on a private goal_trace.h RAM image.

Print relative MCU tick intervals, IMU transfer evidence and markers as JSON.
One short boot per dump. No host clock alignment, physical reset inference,
live device access or decoder for the older 42-byte UART recordings.
"""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import struct


HEADER = struct.Struct('<8I')
EVENT = struct.Struct('<4I')
KINDS = ('', 'parse', 'result', 'imu_begin', 'imu_end', 'imu_error',
         'reset_command', 'reset_sample', 'drdy', 'status_tx', 'loss')


def ticks(end, start):
    elapsed = (end - start) & 0xffffffff
    if elapsed >= 1 << 31:
        raise ValueError('Reversed or ambiguous tick interval')
    return elapsed


def analyze(raw):
    """Pair diagnostic attempts in one serialized trace, retaining clipped edges."""
    if len(raw) < HEADER.size:
        raise ValueError('Missing header')
    tag, size, boot, flags, origin, total, lost, stop = HEADER.unpack_from(raw)
    if (tag != 0x31545a48 or not boot or not 2 <= size <= 65536 or size & (size-1)
            or len(raw) != HEADER.size + size * EVENT.size or lost not in (0, 1)):
        raise ValueError('Expected one frozen HZT1 image')
    duration = ticks(stop, origin)
    clipped = total > size
    previous = 0
    oldest = None
    active = pending = None
    transfers, goals, markers = [], [], []
    for i in range(max(0, total-size), total):
        stamp, kind, a, b = EVENT.unpack_from(raw, HEADER.size + (i % size) * EVENT.size)
        at = ticks(stamp, origin)
        if not previous <= at <= duration or not 0 < kind < len(KINDS):
            raise ValueError('Bad event order or kind')
        if oldest is None:
            oldest = at if clipped else 0
        previous = at
        name = KINDS[kind]
        if ((name not in ('parse', 'result', 'imu_end') and b)
                or (name in ('imu_begin', 'drdy') and a)):
            raise ValueError('Nonzero reserved field')
        if name == 'parse':
            rx = ticks(b, origin)
            if pending is not None or rx > at or a > 65535:
                raise ValueError('Invalid final byte or overlapping parser')
            pending = dict(count=a, rx=rx, parse=at, result=None, decision=None)
            goals.append(pending)
        elif name == 'result':
            if not 1 <= b <= 6 or a > 65535:
                raise ValueError('Bad goal result')
            if pending is None:
                if not clipped or goals:
                    raise ValueError('Missing parse')
                goals.append(dict(count=a, rx=None, parse=None, result=b, decision=at))
            elif pending['count'] != a:
                raise ValueError('Mismatched goal attempt')
            else:
                pending.update(result=b, decision=at)
                pending = None
        elif name == 'imu_begin':
            if active is not None:
                raise ValueError('Nested IMU read')
            active = dict(begin=at, end=None)
            transfers.append(active)
        elif name in ('imu_end', 'imu_error'):
            if active is None:
                if not clipped or transfers:
                    raise ValueError('Missing IMU start')
                active = dict(begin=None)
                transfers.append(active)
            active['end'] = at
            if name == 'imu_end':
                if a < 4:
                    raise ValueError('Use imu_error for a short header')
                active.update(bytes=a, header_hex=b.to_bytes(4, 'little').hex())
            else:
                active['error'] = a
            active = None
        else:
            if name.startswith('reset_') and a > 1:
                raise ValueError('Bad reset level')
            if name == 'loss':
                lost = 1
            markers.append(dict(tick=at, kind=name, value=a))

    # Integrate the union of serialized read windows. A clipped read still
    # covers its visible portion. Keep the cost bounded for large snapshots.
    starts, ends, cumulative = [], [], [0]
    for transfer in transfers:
        starts.append(oldest if transfer['begin'] is None else transfer['begin'])
        ends.append(duration if transfer['end'] is None else transfer['end'])
        cumulative.append(cumulative[-1] + ends[-1] - starts[-1])

    def busy_until(tick):
        count = bisect_right(ends, tick)
        partial = max(0, tick - starts[count]) if count < len(starts) else 0
        return cumulative[count] + partial

    last_rx = 0
    for i, goal in enumerate(goals):
        if i and goal['count'] != (goals[i-1]['count'] + 1) % 65536:
            raise ValueError('Discontinuous attempt count')
        rx, parse, decision = goal['rx'], goal['parse'], goal['decision']
        goal.update(queue_ticks=None, validation_ticks=None, overlap_ticks=None)
        if lost or parse is None:
            continue
        if rx < last_rx:
            raise ValueError('Out-of-order final byte')
        last_rx = rx
        goal['queue_ticks'] = parse - rx
        if decision is not None:
            goal['validation_ticks'] = decision - parse
        if rx >= oldest and (not clipped or transfers):
            # Without any retained boundary a read may span the entire ring.
            goal['overlap_ticks'] = busy_until(parse) - busy_until(rx)
    return dict(boot=boot, reset_flags=flags, start_tick=origin, duration=duration, clipped=clipped,
                lost=bool(lost), goals=goals, transfers=transfers, markers=markers)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.image.read_bytes()), indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))
