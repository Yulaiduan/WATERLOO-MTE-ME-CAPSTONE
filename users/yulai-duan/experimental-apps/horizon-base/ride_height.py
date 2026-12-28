"""Run python -B ride_height.py to compare stepped and ramped V4 ride commands.

Five scripted height holds (mm), 25 Hz goals and the existing 200 Hz C controller.
Writes CSV and JSON under results/height. World z is independent scoring truth,
never controller input. No device, calibrated limits or physical support sensing.
"""
import csv
import json
import math

import numpy as np

from bridge import HERE, REASONS, Loop, command, compile_host, sample
from sim.plant import Case, DT, NEUTRAL, Plant, REF

TARGETS = (0, 4, 0, -4, 0)
HOLD = 240                     # samples per plateau, 1.2 s
TAIL = 40                      # final 200 ms of each plateau
RENEW = 8                      # one 25 Hz message
BEGIN = 40                     # 200 ms neutral session open
SCENARIOS = {'nominal': {}, 'lag': {'actuator_lag_ms': 10.},
             'weaker': {'spring_scale': .90}, 'stronger': {'spring_scale': 1.10}}


def setpoint(tick, ramp):
    """Limit host changes to 0.8 mm/update for the ramp comparison only."""
    phase, elapsed = divmod(tick, HOLD)
    target = TARGETS[phase]
    if not ramp or phase == 0:
        return target
    start = TARGETS[phase-1]
    return start + (target-start) * min(5, elapsed//RENEW+1) / 5


def trial(lib, calibration, *, ramp, loss_tick=None, physics_s=.001):
    plant = Plant(Case(len(TARGETS)*HOLD*DT), calibration=calibration, physics_dt=physics_s)
    loop = Loop(lib)
    rows = []
    veto = None
    for i in range(HOLD*len(TARGETS)):
        obs = plant.obs
        loads, extra = plant.contacts()
        frame = sample(i, up=obs.up, gyro=obs.gyro, q=obs.q, dq=obs.dq,
                       wheels=obs.wheel, supported=bool(min(loads)>1 and not extra and i!=loss_tick),
                       valid=obs.valid, stamp=round(obs.stamp*1e6))
        goal = None
        if i >= BEGIN and i % RENEW == 0:
            goal = command(i*5000, 1+(i-BEGIN)//RENEW, height=setpoint(i, ramp)*.001)
        result = loop.step(frame, goal)
        if i >= BEGIN+RENEW and not result.valid:
            veto = dict(tick=i, reason=REASONS[result.reason])
            break  # Never complete a plateau by substituting the simulator stand pose.
        if result.valid and any(result.wheel):
            raise RuntimeError('Unexpected drive command in a height trial')
        z = float(plant.d.qpos[2] - REF['qpos'][2])*1000
        tilt = math.degrees(math.acos(np.clip(plant.d.xmat[plant.base,8], -1., 1.)))
        rows.append(dict(tick=i, time_s=i*DT, valid=int(result.valid),
                         requested_mm=setpoint(i, ramp), z_from_reset_mm=z,
                         tilt_deg=tilt, min_wheel_N=float(min(loads))))
        plant.step(np.array([*result.hip, *result.wheel]) if result.valid else NEUTRAL)
    summary = dict(veto=veto, calibration=calibration, ramp=ramp, physics_s=physics_s,
                   torque_limit_substeps=plant.sat, holds=[])
    if veto is None:
        summary['holds'] = score(rows)
    return summary, rows


def score(rows):
    """Keep static sag separate from incremental tracking and direction effects."""
    if len(rows) != HOLD*len(TARGETS) or any(r['tick'] != i or
            (i >= BEGIN+RENEW and not r['valid']) for i, r in enumerate(rows)):
        raise ValueError('Height scoring needs every active sample in order')
    z = np.array([r['z_from_reset_mm'] for r in rows]).reshape(-1,HOLD)
    med = np.median(z[:, -TAIL:], axis=1)
    scores = []
    for i, target in enumerate(TARGETS):
        section = rows[i*HOLD:(i+1)*HOLD]
        change = float(med[i]-med[0])
        item = dict(target_mm=target, z_from_reset_mm=float(med[i]),
                    change_mm=change, incremental_error_mm=change-target,
                    peak_tilt_deg=max(r['tilt_deg'] for r in section),
                    min_wheel_N=min(r['min_wheel_N'] for r in section))
        if i:
            direction = np.sign(target-TARGETS[i-1])
            relative = z[i]-med[0]-target
            item['overshoot_mm'] = float(max(0., max(relative*direction)))
            outside = np.flatnonzero(abs(relative)>.5)
            settled = int(outside[-1]+1) if len(outside) else 0
            item['settled_ms'] = round(1000*DT*settled) if settled <= HOLD-TAIL else None
        scores.append(item)
    return scores


def main():
    lib = compile_host()
    folder = HERE/'results'/'height'
    folder.mkdir(exist_ok=True, parents=True)
    report = {}
    for case, calibration in SCENARIOS.items():
        for ramp in (False, True):
            name = case + ('_ramp' if ramp else '_step')
            summary, trace = trial(lib, calibration, ramp=ramp)
            report[name] = summary
            with (folder/(name+'.csv')).open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=trace[0].keys())
                writer.writeheader()
                writer.writerows(trace)
            print(name, summary['veto'] or [round(h['z_from_reset_mm'], 3) for h in summary['holds']])
    (folder/'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
