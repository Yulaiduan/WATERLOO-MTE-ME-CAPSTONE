"""Run python -B steering_budget.py for the offline V4 steering comparison.

Reads simulated 200 Hz drive traces (m/s, rad, s) directly from drive_probe.
Prints JSON for seconds 1–2 only. The differential-drive conversion is a
reference calculation, not a tire model or a measurement from hardware.
"""
import json
import math

import numpy as np

from drive_probe import DT, REF, Plant, compile_host, summary, trace

START, END = round(1 / DT), round(2 / DT)


def geometry():
    """Nominal wheel centre separations at reset, in forward and left axes."""
    sim = Plant('stand')
    world = sim.d.xpos[sim.wheels] - sim.d.xpos[sim.base]
    body = world @ sim.d.xmat[sim.base].reshape(3, 3)
    left, forward = body[:, 0], -body[:, 1]
    track = left[::2].mean() - left[1::2].mean()
    length = forward[:2].mean() - forward[2:].mean()
    if not track > 0 or not length > 0:
        raise ValueError('Invalid fixture wheel order or dimensions')
    return float(track), float(length)


def budget(rows, track, length):
    """Require an uninterrupted drive record and a valid endpoint at 2 s."""
    if not all(math.isfinite(x) and x > 0 for x in (track, length)):
        raise ValueError('Positive finite dimensions required')
    if len(rows) <= END or any(r['tick'] != i or abs(r['time_s'] - i*DT) > 1e-9
                               or not math.isfinite(r['time_s']) for i, r in enumerate(rows)):
        raise ValueError('Missing or out-of-order drive samples')
    veto = next((r for r in rows if r['tick'] >= 48 and not r['valid']), None)
    if veto:
        return dict(veto_s=veto['time_s'], reason=veto['reason'], window=None)

    w = summary(rows)['window']
    req, obs = w['request_delta_m_s'], w['loaded_delta_m_s']
    desired = float(np.mean([r['active_yaw_rad_s'] for r in rows[START:END]]))
    headings = np.unwrap([r['yaw_rad'] for r in rows[START:END+1]])
    actual = float(headings[-1] - headings[0]) / ((END-START)*DT)
    if not all(math.isfinite(x) for x in (req, obs, desired, actual, w['mean_abs_lat_slip_m_s'])):
        raise ValueError('Non-finite steering data')
    # Parallel wheels have lateral velocities v_y + yaw_rate*x. The front
    # and rear velocities differ by yaw_rate*length for every common v_y.
    turn = abs(desired) > 1e-9
    result = dict(
        request_delta_m_s=req, delivered_delta_m_s=obs,
        desired_rad_s=desired, from_wheels_rad_s=obs/track, actual_rad_s=actual,
        mixer_gap_rad_s=desired-req/track,
        speed_gap_rad_s=(req-obs)/track,
        yaw_gap_rad_s=obs/track-actual,
        delivered_fraction=obs/req if turn and abs(req) > 1e-9 else None,
        yaw_fraction_of_delivered=actual*track/obs if turn and abs(obs) > 1e-9 else None,
        overall_fraction=actual/desired if turn else None,
        requested_front_minus_rear_lateral_m_s=desired*length,
        requested_min_peak_lateral_m_s=abs(desired)*length/2,
        achieved_min_peak_lateral_m_s=abs(actual)*length/2,
        mean_abs_contact_lateral_m_s=w['mean_abs_lat_slip_m_s'])
    return dict(veto_s=None, reason=None, window=result)


def main():
    track, length = geometry()
    lib = compile_host()
    runs = {}
    for step in (.001, .0005):
        for name, direction in [('left', 1), ('right', -1), ('straight', 0)]:
            runs[f'{name}_{round(step*1e6)}us'] = budget(trace(lib, step, direction), track, length)
    print(json.dumps(dict(fixture=REF['revision'], track_m=track, wheelbase_m=length,
                          window_s=[START*DT, END*DT], runs=runs), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
