"""Check the intended crank phase and compare two offline contact decisions.

Run python -B -m cad.installed_suspension CHASSIS.zip V127.zip [--refine|--trim].
JSON uses SI except tagged angles, lengths, rates and times. The nominal
300 lb/in spring has an estimated 13.5 mm preload at lambda2 = 0. The V4
mounts, replicated front-right load law and ideal load sensing are hypotheses.
This experiment does not establish a physical clearance or a hardware limit.
"""
import argparse
from dataclasses import replace
import json
import math
from pathlib import Path

import numpy as np

from bridge import compile_host
from cad.assembly_import import require
from cad.f03_trials import FourCorner, Profile, Trial, corner_data
from cad.suspension import SPRINGS, measure
from cad.suspension_trials import experiment, static_load, wrap_check
from combined_control import DT

RIDE_H = math.pi / 6
PRELOAD_MM = 13.5


def indexed_route(export):
    """At H=60 deg the intended pin must coincide with the exported H=0 pin."""
    c, s = math.cos(math.pi/3), math.sin(math.pi/3)
    route = replace(export, pin_y=c*export.pin_y-s*export.pin_z,
                    pin_z=s*export.pin_y+c*export.pin_z)
    require(np.allclose(route.cable(math.pi/3), export.cable(0.), rtol=0., atol=1e-9),
            'incorrect crank phase')
    return route


def compression_at_ride(export, route, preload_mm=PRELOAD_MM):
    """Map spring compression at lambda2=0 to the fixture's H=30 deg setting.

    lambda2=90 deg-H. The reference at H=90 has the exported H=30
    crank angle. Only evaluate the cable there, without moving the fixture.
    """
    require(math.isfinite(preload_mm) and preload_mm >= 0., 'invalid preload')
    reference = export.cable(RIDE_H)[0]
    return preload_mm + .5*(route.cable(RIDE_H)[0]-reference)


def spring_table(route, coil, ride_mm):
    """Tension and signed assistance with the same fixed cable setting at all H."""
    takeup = 2*(ride_mm + route.seat-coil.free_mm + route.extension(RIDE_H))
    rows = []
    for deg in range(0, 61, 5):
        h = math.radians(deg)
        state = route.evaluate(h, coil, takeup)
        rows.append(dict(H_deg=deg, lambda2_deg=90-deg, arm_mm=-route.cable(h)[1],
                         rope_N=state['force_N']/2, **state))
    return dict(spring_lb_in=coil.lb_in, rope_rate_N_mm=coil.rate/4,
                ride_assist_Nm=rows[6]['support_Nm'], poses=rows)


def compare(lib, data, route, ride_mm, force, step):
    """Replay both gates with identical initial state, commands and time grid."""
    runs = {}
    for mode in ('point', 'interval'):
        result = experiment(lib, data, route, SPRINGS[0], ride_mm, force, step,
                            interval=mode == 'interval')
        runs[mode] = result
        require(result['status'] != 'range exit', 'outside folded cable interval')
        if result['veto']:
            result['veto']['time_ms'] = result['veto']['tick'] * DT * 1000
    point, interval = runs.values()
    if point['low_load']:
        first = point['low_load'][0]
        require(interval['low_load'] and first['start_ms'] == interval['low_load'][0]['start_ms'],
                'contact changed before first event')
        stop = interval['veto']
        require(stop and stop['reason'] == 'support' and
                0. <= stop['time_ms']-first['start_ms'] < 1000*DT,
                'load loss was not latched at the next read')
    else:
        require(point == interval, 'gate changed a fully supported trial')
    return runs


def trim_study(lib, data, route, ride, demand):
    """Compare the estimated preload to mean gravity balance, with unchanged gains."""
    coil = SPRINGS[0]
    slope = -route.cable(RIDE_H)[1]*coil.rate/2000  # N m per mm of spring preload
    require(slope > 0., 'non-assisting geometry')
    delta = demand/slope - ride
    trials = []
    for shift in (-1., 0., 1., delta):
        for force in (0., 150.):
            result = experiment(lib, data, route, coil, ride+shift, force, .0005, interval=True)
            trials.append(dict(preload_mm=PRELOAD_MM+shift, **result))
    return dict(assist_per_mm_Nm=slope, balance_preload_mm=PRELOAD_MM+delta, trials=trials)


def report(chassis, dynamic, refine=False, trim=False):
    export, _, _ = measure(chassis, dynamic)
    route = indexed_route(export)
    ride = compression_at_ride(export, route)
    data = corner_data(dynamic, 'belt')
    probe = FourCorner(data, Trial(), Profile())
    demand = static_load(probe, RIDE_H)
    springs = [spring_table(route, coil, ride) for coil in SPRINGS]
    lib = compile_host()
    if trim:
        return trim_study(lib, data, route, ride, demand)
    steps = (.001, .0005, .00025, .000125) if refine else (.001, .0005)
    cases = [compare(lib, data, route, ride, force, step)
             for step in steps for force in (0., 150., 400.)]
    return dict(scope='V127 with V4 mounts, intended crank phase, no extra payload. '
                      '700 lb/in is static sensitivity only. Ideal contact history.',
                mass_kg=float(probe.m.body_mass.sum()), preload_mm=PRELOAD_MM,
                ride_mm=ride, mean_demand_Nm=demand, springs=springs,
                assist_fraction=springs[0]['ride_assist_Nm']/demand,
                turnover_deg=math.degrees(route.turnover), wrap=wrap_check(route),
                trials=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chassis', type=Path)
    parser.add_argument('dynamic', type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--trim', action='store_true', help='only run the preload sensitivity')
    selection.add_argument('--refine', action='store_true', help='also run 0.25 and 0.125 ms')
    args = parser.parse_args()
    print(json.dumps(report(args.chassis, args.dynamic, args.refine, args.trim), indent=2, allow_nan=False))
