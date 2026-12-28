"""Run python -B standing_trials.py for matched, offline V4 standing trials.

Inputs are scripted heights (mm), hip preload shifts (N m), transport delay
(ms), actuator lag (ms) and external force pulses (N). Write CSV and JSON to
results/standing with independent world-height scores and host timings.
The reduced prediction omits contact dynamics, lag, preload errors and slew.
No validated hardware limits, contact sensing, real-time execution or I/O.
"""
from collections import deque
import csv
from dataclasses import asdict, dataclass, replace
from functools import partial
import json

import numpy as np

from bridge import HERE, RIDE, compile_host
from combined_control import (DT, HOLD, J, MPC_BOUND, NEUTRAL, REF, SEED, WIDTH,
                              HeightMPC, LoadedPlant, Trial, design, run)
from compare_controls import Plant, STEPS, recovery_ms, settings
from ride_height import BEGIN, RENEW


@dataclass(frozen=True)
class Profile:
    delay_ms: int = 2
    preload_shift_Nm: float = 0.    # positive adds vertical assistance at each hip
    lag_ms: float = 0.
    torque_scale: float = 1.
    force_N: float = 150.
    loss_tick: int | None = None


PROFILES = {
    'baseline': Profile(delay_ms=0),
    'transport': Profile(),
    'lag': Profile(lag_ms=10.),
    'less_assist': Profile(preload_shift_Nm=-4.),
    'more_assist': Profile(preload_shift_Nm=4.),
    'derated': Profile(torque_scale=.5),
    'derated_lag': Profile(torque_scale=.5, lag_ms=10.),
    'overload': Profile(force_N=400.),
    'feedback_loss': Profile(loss_tick=3*HOLD + WIDTH),
}


class StandingPlant(LoadedPlant):
    """Delay the slewed setpoint by whole physics steps before the PD servo."""

    def __init__(self, trial, *, profile):
        steps = profile.delay_ms / (1000 * trial.physics_s)
        if not np.isfinite(steps) or steps < 0 or steps != int(steps):
            raise ValueError('Delay must span an integer number of physics steps')
        self.delay_steps = int(steps)
        self.assist = profile.preload_shift_Nm
        if not np.isfinite(self.assist):
            raise ValueError('Expected a finite preload shift')
        super().__init__(trial)
        if profile.loss_tick is not None:
            self.case = replace(self.case, loss=(profile.loss_tick, profile.loss_tick+1))

    def reset(self, seed=None):
        self.delayed = deque(NEUTRAL.copy() for _ in range(self.delay_steps))
        self.peak_rate = 0.
        return super().reset(seed)

    def support(self, q):
        # At ride, positive hip rotation retracts the wheel. An assisting
        # spring exerts negative torque. Shift its bias without scaling slope.
        return super().support(q) - self.assist

    def _forces(self):
        self.peak_rate = max(self.peak_rate, float(abs(self.d.qvel[self.h]).max()))
        current = self.target
        self.delayed.append(current.copy())
        self.target = self.delayed.popleft()
        try:
            super()._forces()
        finally:
            self.target = current


class EnvelopeMPC(HeightMPC):
    """Minimize the same quadratic cost with linear hip torque/speed limits."""

    def __init__(self, loop, *, torque_scale):
        super().__init__(loop)
        p = settings()
        self.kp, self.kd = p['hip_kp_Nm_rad'], p['hip_kd_Nm_s_rad']
        self.stall = REF['hip_stall_Nm'] * torque_scale
        self.speed_limit = REF['hip_free_rad_s']
        if not 0 < self.stall < np.inf:
            raise ValueError('Expected positive finite hip torque')
        # Reconstruct the same local rolling geometry as controllers.reduced.
        sim = Plant('stand')
        xy = (sim.d.xpos[sim.wheels]-sim.d.xpos[sim.base]) @ sim.d.xmat[sim.base].reshape(3, 3)
        self.mapping = -np.column_stack((np.ones(4), xy[:, 1], xy[:, 0])) / J

        # Maps from [x0, u0 ... u39] to q and dq at the START of each
        # interval. x0 and u are relative to the current ride goal.
        a, b, *_ = design(DT)
        n = 4 * STEPS
        state = np.eye(6, 6+n)
        states = []
        for k in range(STEPS):
            states.append(state)
            state = a @ state
            state[:, 6+4*k:10+4*k] += b
        q = np.vstack([self.mapping @ s[:3] for s in states])
        dq = np.vstack([self.mapping @ s[3:] for s in states])
        self.z = np.column_stack((q[:, :6], 1.-q[:, 6:].sum(axis=1)))
        self.dz = np.column_stack((dq[:, :6], -dq[:, 6:].sum(axis=1)))
        torque = self.kp*(np.eye(n)-q[:, 6:]) - self.kd*dq[:, 6:]
        slope = self.stall / self.speed_limit
        # |tau|/stall + |dq|/free <= 1 gives four signed half-spaces.
        self.signs = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
        self.C = np.vstack([np.eye(n), -np.eye(n)] +
                           [(t*torque + v*slope*dq[:, 6:])/self.kp for t, v in self.signs])
        self.dual_map = np.linalg.solve(self.H, self.C.T)
        self.gram = self.C @ self.dual_map
        self.frame = None
        self.motor_ticks = 0
        self.failure = None
        self.plan = None

    def bounds(self, state):
        q, dq = self.z @ state, self.dz @ state
        # At k=0 use measured hip positions and speeds, including corner
        # deflection the six-state rigid support approximation cannot represent.
        if self.frame is None:
            raise ArithmeticError('Missing hip measurements')
        q[:4] = np.asarray(self.frame.q) - RIDE
        dq[:4] = np.asarray(self.frame.dq)
        if np.any(abs(dq[:4]) > self.speed_limit):
            raise ArithmeticError('Hip above modeled free speed')
        offset = self.kp*q + self.kd*dq
        limits = [np.full(2*len(q), MPC_BOUND)]
        for t, v in self.signs:
            limits.append((self.stall*(1.-v*dq/self.speed_limit) + t*offset)/self.kp)
        return np.concatenate(limits)

    def correct(self, x):
        self.plan = None
        try:
            return self.solve(x)
        except ArithmeticError as error:
            self.failure = str(error)
            raise

    def solve(self, x):
        state = np.append(x, -self.loop.state.height / J)
        free = self.free @ state
        limits = self.bounds(state)
        # Minimize distance from the free plan in the H metric. Adding
        # multiplier lambda_j moves the plan by -H^-1 C_j^T lambda_j.
        # Keep previous active constraints tight until a multiplier hits zero.
        plan = free.copy()
        active = []
        lam = np.empty(0)
        inverse = np.empty((0, 0))  # inverse Gram matrix of active rows
        incoming = None
        for iteration in range(201):
            self.iterations = max(self.iterations, iteration)
            if incoming is None:
                violation = self.C @ plan - limits
                j = int(violation.argmax())
                if violation[j] <= 1e-9:
                    plan = np.clip(plan, -MPC_BOUND, MPC_BOUND)
                    residual = float((self.C @ plan - limits).max())
                    if not np.isfinite(plan).all() or residual > 1e-8:
                        raise ArithmeticError('Plan violates constraints')
                    if active and (lam.min() < -1e-8 or
                                   abs(violation[active]).max() > 1e-8 or
                                   abs(plan-free+self.dual_map[:, active] @ lam).max() > 1e-8):
                        raise ArithmeticError('Inconsistent active constraints')
                    self.residual = max(self.residual, residual)
                    self.active += bool(active)
                    self.motor_ticks += any(i >= 2*len(free) for i in active)
                    self.plan = plan
                    return plan[:4]
                incoming = 0.

            cross = self.gram[active, j]
            coef = inverse @ cross
            schur = self.gram[j, j] - cross @ coef
            # A dependent row cannot reduce the violation until a previous
            # bound is released. If none can be released, veto the request.
            step = (self.C[j] @ plan - limits[j])/schur if schur > 1e-12 else np.inf
            positive = np.flatnonzero(coef > 1e-10)
            if len(positive):
                drop = positive[np.argmin(lam[positive]/coef[positive])]
                release = lam[drop]/coef[drop]
            else:
                release = np.inf
            length = min(step, release)
            if not np.isfinite(length) or length < 0:
                raise ArithmeticError('Incompatible or ill-conditioned limits')
            incoming += length
            lam -= length*coef
            plan -= length*(self.dual_map[:, j] - self.dual_map[:, active] @ coef)
            if release < step:
                # Remove one row with a Schur downdate.
                inverse -= np.outer(inverse[:, drop], inverse[drop])/inverse[drop, drop]
                inverse = np.delete(np.delete(inverse, drop, axis=0), drop, axis=1)
                active.pop(drop)
                lam = np.delete(lam, drop)
            else:
                # Block inverse after appending the satisfied constraint.
                augmented = np.append(-coef, 1.)
                updated = np.outer(augmented, augmented)/schur
                updated[:-1, :-1] += inverse
                inverse = updated
                active.append(j)
                lam = np.append(lam, incoming)
                incoming = None
        raise ArithmeticError('Envelope MPC failed to converge')

    def diagnostics(self):
        return dict(motor_constraint_ticks=self.motor_ticks, solver_failure=self.failure,
                    max_constraint_violation_rad=self.residual)


def evaluate(lib, profile, physics_s, law):
    if law not in ('lqr', 'envelope'):
        raise ValueError('Expected lqr or envelope')
    trial = Trial(force_N=profile.force_N, physics_s=physics_s,
                  hip_torque_scale=profile.torque_scale, actuator_lag_ms=profile.lag_ms)
    plant = StandingPlant(trial, profile=profile)
    stats, rows = run(lib, trial, 'lqr' if law == 'lqr' else 'mpc', plant=plant,
                      mpc_factory=partial(EnvelopeMPC, torque_scale=profile.torque_scale))
    # Also check initial stance and both returns to neutral. These windows
    # begin at enable or the zero command, with no applied pulse to subtract.
    for phase, hold in enumerate(stats['holds']):
        if not hold['target_mm']:
            start = phase*HOLD if phase else BEGIN + RENEW
            segment = rows[start:(phase+1)*HOLD]
            hold['absolute_recovery_ms'] = recovery_ms([
                r['tilt_deg'] if abs(r['z_from_reset_mm']) <= .5 else np.inf
                for r in segment])
    stats['peak_hip_rate_rad_s'] = plant.peak_rate
    stats['torque_limit_ms'] = 1000*physics_s*stats['torque_limit_substeps']
    return stats, rows


def main():
    folder = HERE / 'results' / 'standing'
    folder.mkdir(parents=True, exist_ok=True)
    lib = compile_host()
    results = dict(fixture=REF['revision'], seed=SEED, calibration=settings(),
                   period_s=DT, hold_ticks=HOLD, pulse_ticks=WIDTH, cases={})
    for name, profile in PROFILES.items():
        for physics_s in (.001, .0005):
            key = f'{name}_{round(physics_s*1e6)}us'
            case = results['cases'][key] = dict(inputs=asdict(profile), physics_s=physics_s)
            for law in ('lqr', 'envelope'):
                stats, rows = evaluate(lib, profile, physics_s, law)
                case[law] = stats
                with (folder / f'{key}_{law}.csv').open('w', newline='') as file:
                    writer = csv.DictWriter(file, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows(rows)
                print(key, law, stats['veto'] or
                      dict(absolute_recovery_ms=[h['absolute_recovery_ms'] for h in stats['holds']],
                           torque_limit_ms=stats['torque_limit_ms']))
    (folder / 'summary.json').write_text(json.dumps(results, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
