"""python -B load_probe.py prints V4 hip-torque versus tire-load diagnostics.
Inputs are hip position/rate (rad, rad/s), wheel speed (m/s), body up and
output torque (N m). Estimates are in N. Offline only, no control authority.
"""
import json

import numpy as np

from bridge import compile_host
from exercise import exercise
from sim.plant import DT, LINK, NAMES, NEUTRAL, Plant, RADIUS, REF


class StaticLoads:
    """Virtual work for the ideal knee coupling with wheel angle held fixed."""

    def __init__(self, model):
        def component(part):
            bodies = [model.body(n+'_'+part).id for n in NAMES]
            return model.body_mass[bodies], -model.body_ipos[bodies, 1]

        upper, a = component('upper')
        lower, b = component('lower')
        wheel, _ = component('wheel')
        g = -model.opt.gravity[2]
        self.vertical = g*(upper*a + lower*(LINK+b) + wheel*2*LINK)
        self.fore_aft = g*(upper*a + lower*(LINK-b))
        self.spring = np.asarray(REF['support_Nm'])
        self.damping = {}
        for kind in ('hip', 'spin'):
            dofs = [model.joint(n+'_'+kind).dofadr[0] for n in NAMES]
            self.damping[kind] = model.dof_damping[dofs]

    def estimate(self, q, dq, wheel, up, hip_Nm, spring_scale=1.):
        """Signed force assuming vertical reactions and negligible accelerations."""
        q, dq, wheel, up, hip_Nm = (np.asarray(v, dtype=float) for v in (q,dq,wheel,up,hip_Nm))
        if (any(v.shape != (4,) or not np.isfinite(v).all() for v in (q,dq,wheel,hip_Nm))
                or up.shape != (3,) or not np.isfinite(up).all() or up[2] < .5
                or abs(up @ up-1) > .02 or not np.all((q >= 2*np.pi/3) & (q <= np.pi))
                or not np.isfinite(spring_scale) or spring_scale <= 0):
            raise ValueError('Require four valid corners, body up and a positive spring scale')
        c = np.cos(q)
        gravity = -c*up[2]*self.vertical + np.sin(q)*up[1]*self.fore_aft
        spring = self.spring*spring_scale*c
        # q_knee = pi - 2q. The relative spin rate is wheel/R + dq.
        damping = self.damping['hip']*dq + self.damping['spin']*(wheel/RADIUS + dq)
        return (gravity - hip_Nm - spring + damping) / (-2*LINK*c*up[2])


def capture(sim, estimator):
    obs = sim.obs
    inputs = (obs.q, obs.dq, obs.wheel, obs.up, sim.applied[:4])
    nominal = estimator.estimate(*inputs)
    biased = estimator.estimate(*inputs, spring_scale=1.1)
    # Score only after computing estimates. No labels enter the estimator.
    actual, other = sim.contacts()
    if other or not obs.valid:
        raise ValueError('Requires valid feedback and wheel-only contact for scoring')
    return nominal, biased, actual


def score(predicted, actual):
    """Each count refers to a single corner in a single 5 ms sample."""
    loss = actual <= 1.
    supported = predicted > 1.
    err = np.abs(predicted-actual)
    return dict(mae_N=float(err.mean()), peak_error_N=float(err.max()),
                estimates_on_loss_N=predicted[loss].tolist(),
                missed_loss=int((loss & supported).sum()),
                false_loss=int((~loss & ~supported).sum()))


def run(lib, case, step):
    rows = []
    estimator = None
    start = None

    def observe(sim, decision):
        nonlocal estimator, start
        if estimator is None:
            estimator = StaticLoads(sim.m)
        if decision.valid and start is None:
            start = len(rows)
        rows.append(capture(sim, estimator))

    if case == 'stand':
        sim = Plant('stand', physics_dt=step)
        estimator = StaticLoads(sim.m)
        for _ in range(round(1/DT)):
            sim.step(NEUTRAL)
        start = 1
        for _ in range(round(1/DT)+1):
            rows.append(capture(sim, estimator))
            sim.step(NEUTRAL)
        fault = None
    else:
        fault = exercise(lib, case, step=step, observe=observe)['fault']
    end = fault['tick']+1 if fault else len(rows)
    nominal, biased, truth = np.asarray(rows).transpose(1,0,2)
    actual = truth[start:end]
    return dict(case=case, step_ms=1000*step, ticks=len(actual), fault=fault,
                loss_samples=int((actual <= 1.).sum()),
                nominal=score(nominal[start:end], actual),
                spring_plus_10pct=score(biased[start:end], actual),
                delay_5ms=score(nominal[start-1:end-1], actual))


if __name__ == '__main__':
    host = compile_host()
    report = [run(host, case, dt) for dt in (.001, .0005)
              for case in ('stand', 'pulse', 'turn', 'strip')]
    print(json.dumps(report, allow_nan=False, indent=2))
