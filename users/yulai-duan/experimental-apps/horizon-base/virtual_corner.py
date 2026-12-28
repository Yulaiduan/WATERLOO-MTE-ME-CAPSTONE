"""Run python -B virtual_corner.py to rehearse the static load sheet in V4.

Sweep an extra downward chassis force (N) in the simulated four-corner stand.
Write FL lengths (mm) and force (N) to results/rig and print the fit as JSON.
Fixed neutral servo targets, flat floor, no physical fixture or actuator I/O.
"""
import csv
import json
from pathlib import Path

import numpy as np

from corner_load import HEADER, PASSES, analyze
from sim.plant import DT, NEUTRAL, Plant

PROFILES = {'reference': {}, 'soft_servo': {'hip_kp_Nm_rad': 280.},
            'weak_support': {'spring_scale': .9}}


def rehearse(profile):
    sim = Plant('stand', calibration=PROFILES[profile])
    hip = sim.m.joint('FL_hip').id
    wheel = sim.wheels[0]
    groups = {'fit': (0, 40, 80, 120, 160), 'repeat': (10, 45, 85, 115, 150)}
    rows = []
    duration, window = round(3.5 / DT), round(.2 / DT)
    worst_span = np.zeros(3)
    for cycle, direction in PASSES:
        forces = groups[cycle]
        if direction == 'unload':
            forces = reversed(forces)
        for applied in forces:
            held = []
            for i in range(duration):
                # A load at the chassis COM is shared. Measure the actual FL
                # reaction rather than assuming a quarter of the input.
                sim.d.xfrc_applied[sim.base, 2] = -applied
                sim.step(NEUTRAL)
                loads, extra = sim.contacts()
                if min(loads) <= 1 or extra or sim.sat or sim.bound_hits:
                    raise RuntimeError('Lost support or reached a simulated actuator bound')
                if i >= duration - window:
                    plate = 1000 * sim.d.xanchor[hip, 2]  # floor z = 0
                    radius = 1000 * sim.d.xpos[wheel, 2]
                    held.append([loads[0], plate - radius, plate])
            span = np.ptp(held, axis=0)
            worst_span = np.maximum(worst_span, span)
            if span[0] > .1 or max(span[1:]) > .1:
                raise RuntimeError(f'Unsettled simulated hold {profile} {applied} N: {span}')
            rows.append(['FL', 'simulated_' + profile, cycle, direction, *np.mean(held, axis=0)])
    return rows, dict(zip(HEADER[-3:], worst_span))


def main():
    folder = Path(__file__).resolve().parent / 'results' / 'rig'
    folder.mkdir(parents=True, exist_ok=True)
    for profile in PROFILES:
        rows, span = rehearse(profile)
        path = folder / f'simulated_{profile}.csv'
        with path.open('w', newline='', encoding='utf-8') as stream:
            csv.writer(stream).writerows([HEADER, *rows])
        with path.open(newline='', encoding='utf-8') as stream:
            result = analyze(stream)
        print(json.dumps(dict(profile=profile, worst_hold_span=span, fit=result), allow_nan=False))


if __name__ == '__main__':
    main()
