"""Run python -B force_replay.py to compare simulated wheel-load signals.
Input is the V4 model and a synthetic axle lift (N). Output JSON counts
5 ms decisions and onset delay. No real sensors, calibration or motor I/O.
"""
from copy import copy
import json

import mujoco as mj
import numpy as np

from bridge import compile_host
from exercise import exercise
from force_channel import NOMINAL, Plates, Profile
from sim.plant import NAMES, NEUTRAL, Plant


PROFILES = {
    'nominal': NOMINAL,
    'tight': Profile(threshold_N=1.),
    'noise': Profile(noise_N=5.),
    'bias': Profile(bias_N=15.),
    'delay': Profile(delay_us=3000),
    'stale': Profile(delay_us=4000),
    'drop': Profile(fault='drop'),
    'stuck': Profile(fault='stuck'),
    'repeat': Profile(fault='repeat'),
}


def vertical_reactions(sim, index):
    """Virtual plate input from the external wheel wrench, separate from labels."""
    # Avoid changing solver warm starts on the integrated state. At the tick
    # boundary the plant has already run forward on the state being scored.
    data = copy(sim.d)
    if index:
        mj.mj_forward(sim.m, data)
    mj.mj_rnePostConstraint(sim.m, data)
    # A support attached at the hub bypasses the instrument under the tire.
    return data.cfrc_ext[sim.wheels, 5] - data.xfrc_applied[sim.wheels, 2]


def sample_ms(sim, index, add):
    offset = index * round(sim.dt*1e6)
    if offset % 1000 == 0:
        add(sim.tick*5000 + offset, vertical_reactions(sim, index))


def lift_force(tick, peak):
    """At 200 Hz, wait 100 ms then ramp up, hold, and release over 700 ms."""
    return np.interp(tick, [20, 80, 100, 160], [0., peak, peak, 0.])


class PlateTrial:
    """Optional extra veto on the timed replay. Never replace the fixture guard."""

    def __init__(self, corner, profile, lift_N):
        if not np.isfinite(lift_N) or lift_N < 0:
            raise ValueError('Expected a finite nonnegative lift')
        self.sensor = Plates(corner, PROFILES[profile], start_us=1300000)
        self.lift_N = lift_N
        self.first_veto = self.first_loss = None
        self.profile = profile

    def observe(self, sim, decision):
        i = self.sensor.corner
        if self.first_loss is None and sim.contacts()[0][i] <= 1. and sim.tick >= 48:
            self.first_loss = sim.tick
        sim.d.xfrc_applied[sim.wheels[i], 2] = lift_force(sim.tick-200, self.lift_N)

    def gate(self, frame):
        states = self.sensor.poll(frame.now)
        if any(s != 'loaded' for s in states):
            frame.supported = 0
            if self.first_veto is None and frame.now >= 240000:
                self.first_veto = dict(tick=frame.now//5000, states=states)

    def summary(self):
        return dict(wheel=NAMES[self.sensor.corner], lift_N=self.lift_N, profile=self.profile,
                    first_scored_veto=self.first_veto, first_loss_tick=self.first_loss)


def record(step, corner, lift_N, *, case='stand', lib=None):
    """Collect the same trajectory once for every candidate. No feedback from the screen."""
    truth, forces = [], []

    def substep(sim, index):
        sample_ms(sim, index, lambda t, f: forces.append(f))
        return True

    def observe(sim, decision):
        loads, other = sim.contacts()
        if other:
            raise RuntimeError('Unexpected non-tire contact')
        truth.append(loads)

    if case == 'stand':
        sim = Plant(case, physics_dt=step)
        for i in range(-200, 200):
            observe(sim, None)
            sim.d.xfrc_applied[sim.wheels[corner], 2] = lift_force(i, lift_N)
            sim.step(NEUTRAL, admit_substep=substep)
        begin, end = 200, 400
    else:
        row = exercise(lib, case, step=step, observe=observe, substep=substep)
        begin, end = 48, (row['fault']['tick']+1 if row['fault'] else len(truth))
    # Include the last settling interval for transport and filter history.
    return np.array(forces[5*(begin-1):5*end]), np.array(truth[begin:end])


def predict(forces, corner, profile):
    """Poll the most recent delivered readings. No contact labels enter here."""
    plates = Plates(corner, profile, start_us=305000)
    states = []
    for ms, loads in enumerate(forces):
        if ms and ms % 5 == 0:
            states.append(plates.poll(ms*1000))
        plates.sample(ms*1000, loads)
    return np.asarray(states)


def score(states, truth):
    """Count each wheel separately. An unknown veto is never a successful detection."""
    if (truth.ndim != 2 or truth.shape[1] != 4 or states.shape != truth.shape
            or not np.isin(states, ['loaded', 'low', 'unknown']).all()
            or not np.isfinite(truth).all()):
        raise ValueError('Mismatched or non-finite labels')
    loss = truth <= 1.
    low, unknown = states == 'low', states == 'unknown'
    delays = []
    for i in range(4):
        changes = np.diff(np.r_[0, loss[:, i], 0])
        for start, stop in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)):
            hits = np.flatnonzero(low[start:stop, i])
            delays.append(int(hits[0])*5 if len(hits) else None)
    return dict(loss_ticks=int(loss.sum()), false_low=int((low & ~loss).sum()),
                unknown_loaded=int((unknown & ~loss).sum()), unknown_loss=int((unknown & loss).sum()),
                missed_ticks=int((~low & loss).sum()), false_loaded=int((states[loss] == 'loaded').sum()),
                delays_ms=delays)


def report():
    lib = compile_host()
    rows = []
    for step in (.001, .0005):
        trials = [('stand', i, lift) for i in range(4)
                  for lift in ((200,) if i < 2 else (200, 240))]
        trials += [(case, 0, 0) for case in ('stand', 'pulse', 'turn', 'strip')]
        for case, corner, lift in trials:
            forces, truth = record(step, corner, lift, case=case, lib=lib)
            results = {name: score(predict(forces, corner, p), truth)
                       for name, p in PROFILES.items() if lift or name == 'nominal'}
            rows.append(dict(case=case, wheel=NAMES[corner] if lift else None, lift_N=lift,
                             step_ms=1000*step, ticks=len(truth), min_N=truth.min(axis=0).tolist(),
                             profiles=results))
    return rows


if __name__ == '__main__':
    print(json.dumps(report(), allow_nan=False, indent=2))
