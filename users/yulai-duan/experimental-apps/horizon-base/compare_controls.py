"""python -B compare_controls.py compares standing C LQR and MPC in the V4 fixture.

Inputs are simulated 200 Hz IMU and hip frames (SI), zero ride offset and
specified moment pulses (N m). Writes CSV traces and JSON to results/c1/.
Uses the app's C11 compiler, MuJoCo and NumPy. No hardware, calibrated plant,
real-time scheduling or communication delay measurements.
"""
import csv
from dataclasses import asdict, dataclass
import json
import math
import platform
import sys
from time import perf_counter_ns

import mujoco
import numpy as np

from bridge import HERE, REASONS, Loop, command, compile_host, sample

sys.path.insert(0, str(HERE / 'sim'))
from controllers import MPC, MPC_BOUND, MPC_DT, MPC_N, design
from plant import CASES, DT, NAMES, NEUTRAL, REF, RIDE, Case, Plant, settings

SEED = 7
STEPS = round(MPC_N * MPC_DT / DT)  # preserve the 200 ms lookahead at 200 Hz
PULSE_END = 130                      # plant.step applies the moment on ticks [100, 130)
ENABLE = 48
PERIOD_NS = round(DT * 1e9)


@dataclass(frozen=True)
class Trial:
    moment_Nm: tuple = CASES['pulse'].moment  # pitch, roll
    physics_s: float = .001
    command_delay_ticks: int = 0
    actuator_lag_ms: float = 0.


TRIALS = {
    'nominal': Trial(),
    'small': Trial((30., 20.)),
    'reverse': Trial((-85., -55.)),
    'half_step': Trial(physics_s=.0005),
    'delay': Trial(command_delay_ticks=1),
    'lag': Trial(actuator_lag_ms=10.),
}


class MatchedMPC(MPC):
    """Use the existing box solver with lifted dynamics on the 5 ms design grid."""

    def __init__(self):
        self.speed = 0.
        A, B, Q, R, P, _ = design(DT)
        # Stack x1 ... xN = S x0 + G [u0 ... u(N-1)]. Last state uses Riccati P.
        S = np.vstack([np.linalg.matrix_power(A, i + 1) for i in range(STEPS)])
        impulse = np.vstack([B, S[:-6] @ B])
        G = np.zeros((6 * STEPS, 4 * STEPS))
        for i in range(STEPS):
            G[6*i:, 4*i:4*i+4] = impulse[:6*(STEPS-i)]
        W = np.kron(np.eye(STEPS), Q)
        W[-6:, -6:] = P
        self.H = G.T @ W @ G + np.kron(np.eye(STEPS), R)
        self.F = G.T @ W @ S
        self.free = -np.linalg.solve(self.H, self.F)
        lo, hi = np.sqrt(np.linalg.eigvalsh(self.H)[[0, -1]])
        self.rate = 1. / hi**2
        self.beta = (hi - lo) / (hi + lo)
        self.active = self.iterations = 0
        self.residual = 0.


def recovery_ms(after_pulse_deg):
    """Time to stay within 0.5 deg through the end, with >=200 ms confirmation."""
    above = np.flatnonzero(np.asarray(after_pulse_deg) > .5)
    first = int(above[-1]) + 1 if len(above) else 0
    if len(after_pulse_deg) - 1 - first >= round(.2 / DT):
        return round(first * DT * 1000)
    return None


def timing(times_ns):
    if not times_ns:
        return None
    elapsed = np.asarray(times_ns)
    return dict(calls=len(elapsed), median_us=float(np.median(elapsed) / 1000),
                p99_us=float(np.percentile(elapsed, 99) / 1000),
                max_us=float(elapsed.max() / 1000),
                missed_release=int((elapsed >= PERIOD_NS).sum()),
                imu_age_over_2ms=int((elapsed > 2_000_000).sum()))


def decide(loop, solver, frame, goal):
    """C validates both paths. Only the candidate replaces the four hip targets."""
    start = perf_counter_ns()
    decision = loop.step(frame, goal)
    hip = None
    if decision.valid:
        if solver is None:
            hip = np.array(decision.hip)
        else:
            try:
                delta = solver.correct(np.array(decision.x, dtype=float))
                if delta.shape == (4,) and np.isfinite(delta).all() and max(abs(delta)) <= MPC_BOUND:
                    hip = np.float32(RIDE) + delta.astype(np.float32)
            except ArithmeticError:
                pass  # None on a valid C frame is a solver failure, never use the C output.
    return decision, hip, perf_counter_ns() - start


def at_bound(hip):
    # Both paths deliver float32 absolute angles. Allow one rounding step at ride.
    return bool(np.any(abs(hip.astype(float) - RIDE) >= MPC_BOUND - 2e-7))


def replay(lib, frames):
    """Run both laws on one recorded sequence. Never feed replay outputs to the plant."""
    loop, solver = Loop(lib), MatchedMPC()
    errors = []
    failed = saturated = 0
    for frame, goal, reference in frames:
        decision, hip, _ = decide(loop, solver, frame, goal)
        if bytes(decision) != reference:
            raise RuntimeError(f'C decision changed at {frame.now} us')
        if decision.valid:
            if hip is None:
                failed += 1
                continue
            errors.append(float(max(abs(hip - np.array(decision.hip)))))
            saturated += at_bound(hip)
    return dict(frames=len(frames), compared=len(errors), solver_failures=failed,
                max_hip_difference_deg=math.degrees(max(errors)) if errors else None,
                mpc_bound_ticks=saturated)


def tilt(sim):
    return math.degrees(math.acos(np.clip(sim.d.xmat[sim.base, 8], -1., 1.)))


def run(lib, trial, solver=None, *, capture=False):
    """Independent closed loop from the same reset. Abort on any active-session veto."""
    sim = Plant(Case(CASES['pulse'].seconds, moment=trial.moment_Nm),
                calibration=dict(command_delay_ticks=trial.command_delay_ticks,
                                 actuator_lag_ms=trial.actuator_lag_ms),
                seed=SEED, physics_dt=trial.physics_s)
    loop = Loop(lib)
    frames, trace, times, angles = [], [], [], []
    fault = None
    saturated = failed = 0
    for i in range(round(sim.case.seconds / DT)):
        obs = sim.obs
        loads, extra = sim.contacts()
        frame = sample(i, up=obs.up, gyro=obs.gyro, q=obs.q, dq=obs.dq, wheels=obs.wheel,
                       supported=bool(min(loads) > 1 and not extra), valid=obs.valid,
                       stamp=round(obs.stamp * 1e6))
        # Neutral open at 200 ms, then zero-motion holds every 40 ms.
        goal = command(frame.now, 1 + (i-40)//8) if i >= 40 and i % 8 == 0 else None
        decision, hip, elapsed = decide(loop, solver, frame, goal)
        if capture:
            frames.append((frame, goal, bytes(decision)))
        angles.append(tilt(sim))
        if decision.valid:
            times.append(elapsed)
            failed += hip is None
        active = hip is not None
        limited = active and at_bound(hip)
        saturated += limited
        trace.append([i, obs.t, angles[-1], int(active), int(limited), elapsed / 1000,
                      *(hip if active else [None] * 4)])
        if i >= ENABLE and not active:
            fault = dict(tick=i, reason='solver' if decision.valid else REASONS[decision.reason])
            break
        request = NEUTRAL.copy()
        if active:
            request[:4] = hip
        sim.step(request)
    angles.append(tilt(sim))  # include terminal state for the full dwell interval
    stats = dict(fault=fault, solver_failures=failed, hip_bound_ticks=saturated,
                 torque_limit_substeps=sim.sat,
                 peak_tilt_deg=max(angles) if fault is None else None,
                 recovery_ms=recovery_ms(angles[PULSE_END:]) if fault is None else None,
                 host=timing(times))
    if solver is not None:
        stats.update(constrained_solves=solver.active, max_iterations=solver.iterations,
                     max_projected_step_rad=solver.residual)
    return stats, frames, trace


def main():
    out = HERE / 'results' / 'c1'
    out.mkdir(parents=True, exist_ok=True)
    lib = compile_host()
    results = {}
    for name, trial in TRIALS.items():
        lqr, frames, lqr_trace = run(lib, trial, capture=True)
        same = replay(lib, frames)
        mpc, _, mpc_trace = run(lib, trial, MatchedMPC())
        results[name] = dict(inputs=asdict(trial), replay=same, lqr=lqr, mpc=mpc)
        for law, trace in [('lqr', lqr_trace), ('mpc', mpc_trace)]:
            with (out / f'{name}_{law}.csv').open('w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(['tick', 'time_s', 'tilt_deg', 'valid', 'hip_bound', 'host_us',
                                 *(f'hip_{corner}_rad' for corner in NAMES)])
                writer.writerows(trace)
        print(name, 'LQR / MPC peak deg', lqr['peak_tilt_deg'], mpc['peak_tilt_deg'],
              'recovery ms', lqr['recovery_ms'], mpc['recovery_ms'])
    report = dict(fixture=REF['revision'], seed=SEED, calibration=settings(),
                  period_s=DT, prediction_steps=STEPS, bound_rad=MPC_BOUND,
                  python=platform.python_version(), host=platform.platform(),
                  mujoco=mujoco.__version__, numpy=np.__version__, results=results)
    (out / 'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
