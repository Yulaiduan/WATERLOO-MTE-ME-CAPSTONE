"""Compare height and leveling together with python -B combined_control.py.

Scripted mm setpoints and off-centre force pulses in N drive the V4 fixture
only. Save per-tick CSVs and JSON under results/combined. No hardware I/O,
measured loads, calibrated drive limits or real-time solver guarantees.
"""
import csv
from dataclasses import asdict, dataclass
import json

import mujoco
import numpy as np

from bridge import HERE, REASONS, Loop, command, compile_host, sample
from compare_controls import (Case, DT, MPC_BOUND, MatchedMPC, NAMES, NEUTRAL, Plant, REF,
                              SEED, at_bound, decide, design, recovery_ms, tilt, timing)
from controllers import J
from ride_height import BEGIN, HOLD, RENEW, TARGETS, score, setpoint

WIDTH = round(.15 / DT)
TOTAL = HOLD * len(TARGETS)


@dataclass(frozen=True)
class Trial:
    force_N: float = 150.
    swap_corners: bool = False
    spring_scale: float = 1.
    actuator_lag_ms: float = 0.
    command_delay_ticks: int = 0
    hip_torque_scale: float = 1.
    physics_s: float = .001


TRIALS = {
    'no_pulse': Trial(force_N=0.),
    'nominal': Trial(),
    'swapped': Trial(swap_corners=True),
    'half_step': Trial(physics_s=.0005),
    'lag': Trial(actuator_lag_ms=10.),
    'delay': Trial(command_delay_ticks=1),
    'weak': Trial(spring_scale=.90),
    'derated': Trial(hip_torque_scale=.50),
    'limited': Trial(hip_torque_scale=.15),
    'overload': Trial(force_N=400.),
}


def pulse(tick, swap=False):
    """Start a 150 ms downward force as each nonzero height step begins."""
    phase, elapsed = divmod(tick, HOLD)
    if 0 <= phase < len(TARGETS) and TARGETS[phase] and elapsed < WIDTH:
        return 'FL' if (TARGETS[phase] > 0) != swap else 'RR'
    return None


class LoadedPlant(Plant):
    """Apply the equivalent world wrench at the chassis COM each substep."""

    def __init__(self, trial):
        config = asdict(trial)
        self.force_N = config.pop('force_N')
        self.swap = config.pop('swap_corners')
        super().__init__(Case(TOTAL * DT), physics_dt=config.pop('physics_s'),
                         calibration=config, seed=SEED)

    def _forces(self):
        super()._forces()
        corner = pulse(self.tick, self.swap)
        wrench = self.d.xfrc_applied[self.base]
        wrench[:] = 0.
        if corner:
            # FL and RR hip pivots are fixed in chassis coordinates. Rotate the
            # COM-to-pivot arm with the current free-joint orientation.
            arm = self.m.body(corner + '_upper').pos - self.m.body_ipos[self.base]
            rot = np.empty(9)
            mujoco.mju_quat2Mat(rot, self.d.qpos[3:7])
            x, y, _ = rot.reshape(3, 3) @ arm
            wrench[2:5] = -self.force_N, -y * self.force_N, x * self.force_N


class SingleClip:
    """Isolate clipping order with the same design gain and C state estimate."""

    def __init__(self, loop):
        self.loop = loop
        self.K = design(DT)[-1]

    def correct(self, x):
        offset = -self.K @ x - self.loop.state.height / J
        return np.clip(offset, -MPC_BOUND, MPC_BOUND)


class HeightMPC(MatchedMPC):
    """Optimize total hip offsets about 150 degrees including ride feedforward."""

    def __init__(self, loop):
        super().__init__()
        self.loop = loop
        # x already contains the C height error. v = correction + c*ones
        # for the current constant target. In the total-offset coordinates
        # the cost gradient term becomes F*x - H*ones*c. Keep the box on v.
        ones = np.ones(len(self.H))
        self.free = np.column_stack((self.free, ones))
        self.F = np.column_stack((self.F, -self.H @ ones))

    def correct(self, x):
        return super().correct(np.append(x, -self.loop.state.height / J))

    def diagnostics(self):
        return dict(max_projected_step_rad=self.residual)


def combined_score(rows):
    """Score completed traces only. Dwell must cover both height and tilt."""
    holds = score(rows)
    for phase, item in enumerate(holds):
        item['height_mm'] = REF['qpos'][2]*1000 + item['z_from_reset_mm']
        if not TARGETS[phase]:
            continue
        section = rows[phase*HOLD:(phase+1)*HOLD]
        after = section[WIDTH:]
        # Start at pulse removal. Mark samples outside 0.5 mm as failing
        # the existing tilt dwell test, including subsequent rebounds.
        z = np.array([r['z_from_reset_mm'] for r in after])
        angle = np.array([r['tilt_deg'] for r in after])
        absolute = z - TARGETS[phase]
        relative = absolute - holds[0]['z_from_reset_mm']
        item.update(
            corner=section[0]['corner'],
            tilt_recovery_ms=recovery_ms(angle),
            combined_recovery_ms=recovery_ms(np.where(abs(relative) <= .5, angle, np.inf)),
            absolute_recovery_ms=recovery_ms(np.where(abs(absolute) <= .5, angle, np.inf)),
            worst_height_error_mm=max(abs(r['z_from_reset_mm'] - TARGETS[phase]
                                          - holds[0]['z_from_reset_mm']) for r in section))
    return holds


LAWS = {'lqr': None, 'single_clip': SingleClip, 'mpc': HeightMPC}


def run(lib, trial, law, *, plant=None, mpc_factory=HeightMPC, interval_supported=None):
    """Allow matched offline trials to supply a plant and MPC without changing LQR."""
    if law not in LAWS:
        raise ValueError('Unknown control law')
    if plant is None:
        plant = LoadedPlant(trial)
    loop = Loop(lib)
    factory = mpc_factory if law == 'mpc' else LAWS[law]
    solver = factory(loop) if factory else None
    times = []
    rows = []
    veto = None
    for i in range(TOTAL):
        obs = plant.obs
        loads, extra = plant.contacts()
        # Optional offline history can only withdraw support. Keep the raw
        # instantaneous measurements in the log even if the gate trips.
        supported = bool(min(loads) > 1 and not extra)
        if interval_supported is not None:
            supported = supported and interval_supported()
        frame = sample(i, up=obs.up, gyro=obs.gyro, q=obs.q, dq=obs.dq,
                       wheels=obs.wheel, supported=supported,
                       valid=obs.valid, stamp=round(obs.stamp*1e6))
        goal = None
        target = setpoint(i, ramp=False)
        if i >= BEGIN and i % RENEW == 0:
            goal = command(frame.now, 1+(i-BEGIN)//RENEW, height=target*.001)
        if law == 'mpc':
            solver.frame = frame  # only read within correct(), after C validation
        result, hip, elapsed = decide(loop, solver, frame, goal)
        if result.valid:
            times.append(elapsed)
        active = hip is not None
        if result.valid and any(result.wheel):
            raise RuntimeError('Unexpected drive command')
        corner = pulse(i, trial.swap_corners) if trial.force_N and active else None
        row = dict(tick=i, time_s=i*DT, requested_mm=target, corner=corner,
                   force_N=trial.force_N if corner else 0.,
                   valid=int(active), hip_bound=int(active and at_bound(hip)),
                   height_mm=float(plant.d.qpos[2])*1000,
                   z_from_reset_mm=float(plant.d.qpos[2] - REF['qpos'][2])*1000,
                   tilt_deg=tilt(plant), min_wheel_N=float(min(loads)),
                   other_contact=int(extra), torque_limit_substeps=plant.sat)
        for j, name in enumerate(NAMES):
            row[f'hip_{name}_rad'] = float(hip[j]) if active else None
            row[f'load_{name}_N'] = float(loads[j])
            row[f'applied_{name}_Nm'] = float(plant.applied[j])
        rows.append(row)
        if i >= BEGIN + RENEW and not active:
            veto = dict(tick=i, reason='solver' if result.valid else REASONS[result.reason])
            break
        request = NEUTRAL.copy()
        if active:
            request[:4] = hip
        plant.step(request)
    report = dict(veto=veto, host=timing(times), active_ticks=sum(r['valid'] for r in rows),
                  hip_bound_ticks=sum(r['hip_bound'] for r in rows),
                  torque_limit_substeps=plant.sat,
                  peak_hip_Nm=float(max(plant.peak[:4])),
                  peak_drive_Nm=float(max(plant.peak[4:])),
                  min_wheel_N=min(r['min_wheel_N'] for r in rows[BEGIN+RENEW:]),
                  peak_tilt_deg=max(r['tilt_deg'] for r in rows[BEGIN+RENEW:]),
                  holds=combined_score(rows) if veto is None else [])
    if law == 'mpc':
        report.update(constrained_solves=solver.active, max_iterations=solver.iterations)
        report.update(solver.diagnostics())
    return report, rows


def main():
    lib = compile_host()
    folder = HERE / 'results' / 'combined'
    folder.mkdir(exist_ok=True, parents=True)
    report = dict(fixture=REF['revision'], seed=SEED, period_s=DT,
                  hold_ticks=HOLD, pulse_ticks=WIDTH, cases={})
    for name, trial in TRIALS.items():
        case = report['cases'][name] = dict(inputs=asdict(trial))
        for law in LAWS:
            stats, rows = run(lib, trial, law)
            case[law] = stats
            with (folder / f'{name}_{law}.csv').open('w', newline='') as file:
                writer = csv.DictWriter(file, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            times = [h['combined_recovery_ms'] for h in stats['holds'] if h['target_mm']]
            print(name, law, stats['veto'] or dict(combined_recovery_ms=times))
    (folder / 'summary.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
