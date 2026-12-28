"""python -B unload_detection.py prints offline V4 contact diagnostics as JSON.
Compare 200 Hz specific force (m/s²) warnings with contact labels (N) and
hypothetical delayed load measurements. No hardware, support or command output.
"""
from copy import copy
import json

import mujoco as mj
import numpy as np

from bridge import compile_host
from exercise import exercise
from load_probe import StaticLoads, capture
from sim.plant import DT, NAMES, NEUTRAL, Plant


def warning(accel, threshold=.25):
    """Body-wide change in specific force, using just two successive IMU reports."""
    a = np.asarray(accel, dtype=float)
    if (a.ndim != 2 or a.shape[1] != 3 or len(a) < 2 or not np.isfinite(a).all()
            or not np.isfinite(threshold) or threshold <= 0):
        raise ValueError('Need consecutive finite xyz samples and positive threshold')
    return np.linalg.norm(np.diff(a, axis=0), axis=1) >= threshold


def reference(load_N, dt_ms, rate_hz, tau_ms, threshold_N=10., delivery_ms=1.):
    """Sweep ADC phase on the physics grid. Count captures during one loss.

    Apply a causal first-order response to a piecewise constant input. Delivery
    times refer to the first low reading, including transport and before polling.
    """
    f = np.asarray(load_N, dtype=float)
    if (f.ndim != 1 or len(f) < 3 or not np.isfinite(f).all() or (f < 0).any()
            or not np.isfinite([dt_ms, rate_hz, tau_ms, threshold_N, delivery_ms]).all()
            or min(dt_ms, rate_hz, threshold_N) <= 0 or min(tau_ms, delivery_ms) < 0):
        raise ValueError('Invalid force trace or measurement timing')
    period = 1000 / (rate_hz * dt_ms)
    stride = round(period)
    if stride < 1 or abs(period - stride) > 1e-9:
        raise ValueError('Sensor period must be a whole number of solver steps')
    low = np.flatnonzero(f <= 1.)
    if (not len(low) or low[0] == 0 or low[-1] == len(f)-1
            or (np.diff(low) != 1).any() or f[0] <= threshold_N):
        raise ValueError('Need a single loss bracketed by loaded samples')
    response = f.copy()
    if tau_ms:
        # f[k] acts over [k, k+1). Never charge the filter with future data.
        gain = -np.expm1(-dt_ms / tau_ms)
        for i in range(1, len(f)):
            response[i] = response[i-1] + gain * (f[i-1] - response[i-1])
    # Count late readings separately. A reading on recovery cannot warn in time.
    arrivals = []
    for phase in range(stride):
        idx = np.flatnonzero(response[phase::stride] <= threshold_N) * stride + phase
        idx = idx[idx >= low[0]]
        if len(idx):
            arrivals.append(float((idx[0] - low[0]) * dt_ms + delivery_ms))
    duration = len(low) * dt_ms
    return dict(rate_hz=rate_hz, tau_ms=tau_ms, phases=stride,
                captures=len(arrivals), before_recovery=sum(t < duration for t in arrivals),
                earliest_ms=min(arrivals, default=None), latest_ms=max(arrivals, default=None))


def options(force, step_ms):
    return [reference(force, step_ms, rate, tau)
            for rate in (200, 1000) for tau in (0., 1.)]


class Replay(Plant):
    """Inspect the previous applied torques on a copy before every force refresh."""

    def __init__(self, case, step, start, end):
        self.start, self.end, self.record = start, end, []
        super().__init__(case, physics_dt=step)

    def _forces(self):
        if self.start <= self.tick < self.end:
            snapshot = copy(self)
            snapshot.d = copy(self.d)
            mj.mj_forward(snapshot.m, snapshot.d)
            self.record.append(snapshot.contacts()[0])
        super()._forces()


def event_window(case, step, requests, forces, tick, corner):
    """Replay the untouched command history around the first veto for rig planning."""
    start, stop = tick - 2, tick + 2
    model = Replay(case, step, start, stop)
    for request in requests[:stop]:
        model.step(request)
    trace = np.array(model.record)
    if not np.allclose(trace[::model.substeps], forces[start:stop], atol=1e-7, rtol=0):
        raise RuntimeError('Replay failed to match original control-tick loads')
    f = trace[:, corner]
    i = (tick - start) * model.substeps
    return dict(previous_N=float(f[i-1]), next_N=float(f[i+1]),
                loss_steps=int((f <= 1.).sum()), reference=options(f, step * 1000))


def run(lib, case, step):
    requests, rows, accel, gaps = [], [], [], {}
    estimator = start = scenario = None

    def record(sim):
        nonlocal estimator
        if estimator is None:
            estimator = StaticLoads(sim.m)
        rows.append(capture(sim, estimator))
        accel.append(sim.obs.accel)
        # Distances are diagnostics only. The warning receives no contact data.
        for corner in np.flatnonzero(rows[-1][2] <= 1.):
            gaps[len(rows)-1, corner] = 1e6 * min(
                mj.mj_geomDistance(sim.m, sim.d, sim.tires[corner], g, .1, None)
                for g in range(sim.m.ngeom) if sim.m.geom(g).name in ('floor', 'upper'))

    def observe(sim, decision):
        nonlocal start, scenario
        scenario = sim.case
        if decision.valid and start is None:
            start = sim.tick
        requests.append(np.array([*decision.hip, *decision.wheel]) if decision.valid else NEUTRAL)
        record(sim)

    if case == 'stand':
        sim = Plant(case, physics_dt=step)
        for _ in range(round(1 / DT)-1):
            sim.step(NEUTRAL)
        for _ in range(round(1 / DT)+2):
            record(sim)
            sim.step(NEUTRAL)
        start, fault = 2, None
    else:
        fault = exercise(lib, case, step=step, observe=observe)['fault']
    stop = fault['tick'] + 1 if fault else len(rows)
    static, _, forces = np.asarray(rows).transpose(1, 0, 2)
    unloaded = forces[start:stop] <= 1.
    loss = unloaded.any(axis=1)
    data = np.array(accel[start-1:stop])
    noisy = data + np.random.default_rng(7).normal(0, .05, data.shape)
    traces = {'static': (static[start:stop] <= 1.).any(axis=1),
              'delta_025': warning(data), 'delta_050': warning(data, .50),
              'delta_100': warning(data, 1.), 'noise_005': warning(noisy)}
    traces['delay_5ms'] = warning(accel[start-2:stop-1])
    counts = {key: dict(missed=int((loss & ~flag).sum()),
                        false=int((~loss & flag).sum())) for key, flag in traces.items()}
    events = []
    for i, corner in np.argwhere(unloaded):
        tick = int(start + i)
        events.append(dict(tick=tick, wheel=NAMES[corner], gap_um=gaps[tick, corner],
                           static_N=float(static[tick, corner]),
                           delta_m_s2=float(np.linalg.norm(data[i+1]-data[i])),
                           **event_window(scenario, step, requests, forces, tick, corner)))
    return dict(case=case, step_ms=step*1000, ticks=len(loss), loss_ticks=int(loss.sum()),
                warnings=counts, events=events, fault=fault)


def transfer(step):
    """Synthetic front-left load transfer to an external support at the axle."""
    sim = Plant('stand', physics_dt=step)
    estimator = StaticLoads(sim.m)
    for _ in range(round(1 / DT)):
        sim.step(NEUTRAL)
    accel = [sim.obs.accel]
    force, estimated = [], []
    for i in range(200):
        # 100 ms baseline, ramp for 300 ms, hold 100 ms, release over 300 ms.
        load = np.interp(i, [20, 80, 100, 160], [0., 200., 200., 0.])
        sim.d.xfrc_applied[sim.wheels[0], 2] = load
        sim.step(NEUTRAL)
        static, _, actual = capture(sim, estimator)
        accel.append(sim.obs.accel)
        force.append(actual)
        estimated.append(static[0])
    contacts = np.array(force)
    loss = contacts[:, 0] <= 1.
    idx = np.flatnonzero(loss)
    if not len(idx) or (np.diff(idx) != 1).any() or (contacts[:, 1:] <= 1.).any():
        raise RuntimeError('Expected one sustained front-left loss')
    flags = warning(accel)
    post = np.flatnonzero(flags & (np.arange(len(flags)) > idx[-1]))
    return dict(step_ms=1000*step, loss_ticks=len(idx), first_loss_ms=float((idx[0]+1)*DT*1000),
                min_static_N=float(min(estimated)), warned_during_loss=int((flags & loss).sum()),
                false_ticks=int((flags & ~loss).sum()),
                first_post_warning_ms=float((post[0]-idx[0])*DT*1000) if len(post) else None)


def report(lib):
    cases = [run(lib, case, dt) for dt in (.001, .0005)
             for case in ('stand', 'pulse', 'turn', 'strip')]
    totals = {name: {k: sum(c['warnings'][name][k] for c in cases)
                     for k in ('missed', 'false')} for name in cases[0]['warnings']}
    sustained = np.repeat([180., 0., 180.], [20, 40, 20])
    return dict(ticks=sum(c['ticks'] for c in cases), loss_ticks=sum(c['loss_ticks'] for c in cases),
                warnings=totals, transfer=[transfer(dt) for dt in (.001, .0005)],
                synthetic_20ms=options(sustained, .5), cases=cases)


if __name__ == '__main__':
    print(json.dumps(report(compile_host()), allow_nan=False, indent=2))
