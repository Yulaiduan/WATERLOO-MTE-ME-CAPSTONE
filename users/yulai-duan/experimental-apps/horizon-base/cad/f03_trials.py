"""Replay a trusted F03 dynamic export in an offline, four-corner simulation.

Run python -B -m cad.f03_trials LEG.zip --mode belt for moving belts. The
legacy mode name "cad" selects a shaft-only counterfactual. JSON uses SI
units with explicit ms, mm and degree exceptions. Contact shapes, hip spacing,
spring law and default travel envelope are V4 assumptions. --mate-range
selects the V127 model range without changing the control law.
No hardware inputs, actuation or changes to the canonical model.
"""
import argparse
from copy import copy
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import mujoco as mj
import numpy as np

from bridge import compile_host
from cad.assembly_import import require
from cad.assembly_trials import (D, H, E, K, W, BoundedCorner, FourCorner as BaseCorner,
                                 fit_assist, unloading)
from cad.f03 import folded, reduction
from combined_control import BEGIN, DT, NAMES, RENEW, Trial, run
from standing_trials import Profile


# Input and intermediate shaft angles as functions of folded hip and output.
# The signed coefficients are expressed in the normalized frame, before mirroring.
# The belt case accounts for motion of each belt's parent. The legacy "cad"
# case discards the planar mates and connects only the rotating shafts.
COEFFICIENTS = {
    'cad': ((0., 3.), (0., -1.5)),
    'belt': ((-3., 3.), (-2., 1.5)),
}


def corner_data(path, mode, *, mate_range=False):
    require(mode in COEFFICIENTS, 'unknown coupling')
    if mate_range:
        parts, digest, _, _, mate = reduction(path)
        require(mate is not None, 'the V127 Dynamic export is required for --mate-range')
        return BoundedCorner(parts, np.array(COEFFICIENTS[mode]), digest, tuple(mate['fixture_deg']))
    parts, digest = folded(path)
    require(set(parts) == {'fixed', D, H, E, K, W}, 'wrong F03 transfer groups')
    return parts, np.array(COEFFICIENTS[mode]), digest


def fixture_range(data):
    return data.hip_range_deg if isinstance(data, BoundedCorner) else (120., 180.)


class FourCorner(BaseCorner):
    """Measure actual joint travel in folded coordinates, including the final pose."""

    def reset(self, seed=None):
        ids = self.m.dof_jntid[self.h]
        require(self.m.jnt_limited[ids].all() and
                np.allclose(np.rad2deg(self.m.jnt_range[ids]), fixture_range(self.data)),
                'unexpected simulation hip range')
        self.kq = self.m.jnt_qposadr[self.m.dof_jntid[self.k]]
        self.low = np.array([np.inf, np.inf])
        self.high = -self.low
        return super().reset(seed)

    def _measure_gears(self):
        super()._measure_gears()
        q = self.d.qpos
        pos = np.pi + np.array([-q[self.hq], q[self.kq]])
        self.low = np.minimum(self.low, pos.min(axis=1))
        self.high = np.maximum(self.high, pos.max(axis=1))

    def travel(self):
        bounds = np.rad2deg(np.column_stack((self.low, self.high)))
        return dict(hip_deg=bounds[0].tolist(), knee_deg=bounds[1].tolist())


class ContactProbe(FourCorner):
    """Inspect between controller reads without changing actuator commands."""

    def reset(self, seed=None):
        self.samples_N = []
        return super().reset(seed)

    def observe(self, plant, index):
        if self.tick >= BEGIN + RENEW:
            # After integration, the contact cache still refers to the old
            # position. Recompute on a clone to preserve solver warm starts.
            if index:
                plant = copy(self)
                plant.d = copy(self.d)
                mj.mj_forward(self.m, plant.d)
            loads, other = plant.contacts()
            require(not other, 'unexpected non-tire contact')
            self.samples_N.append(loads)
        return True

    def interval_supported(self):
        """Require all four loads >1 N strictly between the last two reads.

        The controller checks the current endpoint directly. Substep zero
        belongs to the previous read and must not be counted a second time.
        """
        if self.tick <= BEGIN + RENEW:
            return True
        require(len(self.samples_N) == (self.tick-BEGIN-RENEW)*self.substeps,
                'missing contact history')
        interior = self.samples_N[-self.substeps:][1:]
        return all(all(load > 1. for load in row) for row in interior)

    def step(self, command, *, admit_substep=None):
        require(admit_substep is None, 'expected unmodified controller timing')
        return super().step(command, admit_substep=self.observe)


def events(samples, stride):
    """Group adjacent low-load samples. A gate only sees multiples of stride."""
    low = samples.min(axis=1) <= 1.
    changes = np.diff(np.r_[0, low, 0])
    first = (BEGIN+RENEW)*DT
    return [dict(start_ms=round((first+i*DT/stride)*1000, 3), steps=int(j-i),
                 observed_in_loop=bool(i+(-i)%stride < j),
                 wheel=NAMES[np.argmin(samples[i])], minimum_N=float(samples[i:j].min()))
            for i, j in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1))]


def contact_plant(data, force, step):
    """Refine only this instance, keeping 2 ms command delay and 5 ms control."""
    require(step in (.001, .0005, .00025, .000125), 'unsupported contact step')
    trial = Trial(force_N=force, physics_s=max(step, .0005))
    sim = ContactProbe(data, trial, Profile(force_N=force, delay_ms=2))
    return refine_contact(sim, step)


def refine_contact(sim, step):
    """Preserve the wall-clock delay and slew rate on a finer physics grid."""
    require(step in (.001, .0005, .00025, .000125) and sim.dt == max(step, .0005),
            'unsupported contact step')
    if step < sim.dt:
        require(sim.lag == 1. and sim.dt == sim.m.opt.timestep, 'unexpected lag or timestep')
        delay = sim.dt*sim.delay_steps
        sim.slew *= step/sim.dt
        sim.dt = sim.m.opt.timestep = step
        sim.substeps = round(DT/step)
        sim.delay_steps = round(delay/step)
        sim.reset()
    return sim


def probe(path, mode, refine=False, *, mate_range=False):
    data, lib = corner_data(path, mode, mate_range=mate_range), compile_host()
    runs = []
    steps = (.001, .0005, .00025, .000125) if refine else (.001, .0005)
    for force in (150., 400.):
        for step in steps:
            trial = Trial(force_N=force, physics_s=step)
            sim = contact_plant(data, force, step)
            stats, rows = run(lib, trial, 'lqr', plant=sim)
            if stats['veto']:
                sim.observe(sim, 0)  # a veto ends the loop before plant.step
            require(abs(sim.d.time-sim.tick*DT) < 1e-8, 'unexpected controller time')
            loads = np.asarray(sim.samples_N)
            ref = [row['min_wheel_N'] for row in rows[BEGIN+RENEW:]]
            require(np.allclose(loads[::sim.substeps].min(axis=1), ref, atol=1e-8, rtol=0.),
                    'force samples do not align with controller reads')
            runs.append(dict(force_N=force, step_ms=step*1000, controller=stats['veto'],
                             min_N=float(loads.min()), min_tick_N=min(ref),
                             events=events(loads, sim.substeps)))
    return dict(mode=mode, sha256=data[2], fixture_hip_deg=fixture_range(data), runs=runs)


def standing(lib, data, step, force, *, keep_hip=True, assist=0.):
    trial = Trial(force_N=force, physics_s=step)
    profile = Profile(force_N=force, delay_ms=2 if force else 0, preload_shift_Nm=assist)
    sim = FourCorner(data, trial, profile, keep_hip=keep_hip)
    stats, rows = run(lib, trial, 'lqr', plant=sim)
    del stats['host']
    stats.update(mass_kg=float(sum(sim.m.body_mass)), peak_relation_rad=sim.peak_residual,
                 force_N=force, step_ms=1000*step, assist_Nm=assist, hip_reserve=keep_hip,
                 travel=sim.travel(), final_support_N=sim.contacts()[0].tolist())
    return stats, rows


def report(path, mode, *, mate_range=False):
    data = corner_data(path, mode, mate_range=mate_range)
    lib = compile_host()
    heights, contacts = [], []
    for step in (.001, .0005):
        for force, reserve in ((0., True), (150., True), (400., True), (0., False)):
            heights.append(standing(lib, data, step, force, keep_hip=reserve)[0])
        for corner in range(4):
            for lift in ((200.,) if corner < 2 else (200., 240.)):
                contacts.append(unloading(data, step, corner, lift))

    # Fit against no-pulse plateaus only. Preserve primary results even when
    # support or the interpolation bracket fails in the sensitivity trial.
    anchor = standing(lib, data, .001, 0., assist=6.)[0]
    sensitivity = dict(anchor=anchor, checks=[])
    try:
        assist = fit_assist(heights[0], anchor)
    except ValueError as error:
        sensitivity['blocked'] = str(error)
    else:
        sensitivity['interpolated_assist_Nm'] = assist
        sensitivity['checks'] = [standing(lib, data, s, 150., assist=assist)[0]
                                 for s in (.001, .0005)]
    keys = dict(fixed='fixed', input=D, upper=H, shaft=E, lower=K, output=W)
    groups = {name: data[0][k][0] for name, k in keys.items()}
    return dict(mode=mode, sha256=data[2], fixture_hip_deg=fixture_range(data),
                provisional_folded_hip_deg=[180.-v for v in reversed(fixture_range(data))],
                status='offline sensitivity only, physical limits pending',
                groups_kg=groups, shaft_coefficients=data[1].tolist(),
                height=heights, unloading=contacts, sensitivity=sensitivity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--mode', choices=('cad', 'belt'), required=True)
    parser.add_argument('--substeps', action='store_true',
                        help='inspect wheel loads between controller reads in the two pulse trials')
    parser.add_argument('--refine', action='store_true',
                        help='run contact probe with 0.25 and 0.125 ms steps as well')
    parser.add_argument('--mate-range', action='store_true',
                        help='simulate the V127 A06 range, leaving controller limits unchanged')
    args = parser.parse_args()
    try:
        if args.substeps or args.refine:
            result = probe(args.archive, args.mode, args.refine, mate_range=args.mate_range)
        else:
            result = report(args.archive, args.mode, mate_range=args.mate_range)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, BadZipFile, ParseError, RuntimeError,
            np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
