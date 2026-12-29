"""Run python -B -m cad.suspension_trials CHASSIS.zip DYNAMIC.zip offline.

Use the measured front-right cable as a per-corner load law on the existing
F03 moving-belt plant. JSON reports SI, mm, ms and degrees as marked.
Other corners, spring settings, motor limits and contact are sensitivity
assumptions. No hardware I/O, physical stops or approved operating range.
"""
import argparse
import json
import math
from pathlib import Path

import mujoco as mj
import numpy as np

from bridge import compile_host
from cad.assembly_import import require
from cad.f03_trials import ContactProbe, FourCorner, Profile, Trial, corner_data, events, refine_contact
from cad.suspension import SPRINGS, measure, screen, zero
from combined_control import BEGIN, HOLD, RENEW, run
from sim.plant import LINK, RADIUS, NAMES, RIDE, LIMITS
from sim.controllers import MPC_BOUND


def wrap_check(route):
    """Cross-check the planar formula against MuJoCo's spatial tendon solver."""
    y, z, r = route.pulley_y, route.pulley_z, route.radius
    # Add a constant straight leg past the top tangent. The side site
    # chooses the winding seen on the first portion of the cosmetic rope.
    xml = f"""<mujoco><worldbody>
    <geom type="cylinder" name="idler" pos="0 {y/1000} {z/1000}" size="{r/1000} .006" zaxis="1 0 0"/>
    <site name="out" pos="0 {(y+180)/1000} {(z+r)/1000}"/>
    <site name="side" pos="0 {(y-r-2)/1000} {(z+10)/1000}"/>
    <body><joint type="hinge" axis="-1 0 0"/>
    <inertial mass="1" diaginertia="1 1 1" pos="0 0 0"/>
    <site name="in" pos="0 {route.pin_y/1000} {route.pin_z/1000}"/></body>
    </worldbody><tendon><spatial><site site="in"/><geom geom="idler" sidesite="side"/>
    <site site="out"/></spatial></tendon></mujoco>"""
    m = mj.MjModel.from_xml_string(xml)
    d = mj.MjData(m)
    errors = []
    for h in np.linspace(0., math.pi/3, 241):
        d.qpos[0] = h
        mj.mj_forward(m, d)
        measured = (1000*d.ten_length[0]-180., 1000*d.ten_J.item())
        errors.append(np.abs(np.subtract(measured, route.cable(h))))
    require(np.max(errors) < 1e-6, 'tendon wrap disagrees')
    a, b = np.max(errors, axis=0)
    return dict(poses=len(errors), max_length_mm=float(a), max_arm_mm=float(b))


def static_load(sim, h):
    """Common height virtual displacement with all wheel centers held stationary.

    Mean hip demand is independent of the individual normal load distribution.
    Use this level V4 mount without extra payload.
    """
    m, d = sim.m, mj.MjData(sim.m)
    d.qpos[:] = sim.initial_pose
    slope = 2*LINK*math.cos(h)
    d.qpos[2] = RADIUS + 2*LINK*math.sin(h)
    w = h - math.pi/6  # keep absolute wheel rotation at its reset value
    direction = np.zeros(m.nv)
    direction[2] = slope
    for n in NAMES:
        for suffix, q, dq in (('hip', math.pi-h, -1.), ('knee', 2*h-math.pi, 2.),
                              ('spin', -w, -1.), ('input', -math.pi/2, 0.),
                              ('shaft', -.5*h-math.pi/4, -.5)):
            joint = m.joint(n+'_'+suffix)
            d.qpos[joint.qposadr[0]] = q
            direction[joint.dofadr[0]] = dq
    d.qvel[:] = direction
    mj.mj_forward(m, d)
    require(np.max(abs(d.efc_pos[:d.ne])) < 1.e-8, 'inconsistent static coordinates')
    require(np.max(abs(d.cvel[sim.wheels])) < 1.e-8, 'wheel drift in virtual displacement')
    d.qvel[:] = 0.
    mj.mj_forward(m, d)
    demand = float(d.qfrc_bias @ direction)/4
    # Independent finite difference of total potential along the same guide.
    gravity = m.opt.gravity
    U = []
    for sign in (-1., 1.):
        p = mj.MjData(m)
        p.qpos[:] = d.qpos
        mj.mj_integratePos(m, p.qpos, direction, sign*1.e-6)
        mj.mj_forward(m, p)
        U.append(-m.body_mass @ p.xipos @ gravity)
    require(abs((U[1]-U[0])/8.e-6 - demand) < 1.e-5, 'energy derivative disagrees')
    return demand


def servo_limit(sim, h):
    """Maximum static extension torque at the most assisting permitted setpoint."""
    # The C LQR and MPC share the +/-4 deg command envelope. Damping
    # vanishes at rest. A negative result means the servo opposes lift.
    target = max(RIDE - MPC_BOUND, LIMITS[0])
    demand = sim.p['hip_kp_Nm_rad']*(math.pi-h-target)
    return float(np.clip(demand, -sim.stall[0], sim.stall[0]))


def support_screen(route, sim):
    """Optimistic bound. Assume each corner could reach full marked spring travel."""
    stall = float(sim.stall[0])
    rows = []
    for angle in (20., 25.49, 27.5, 28.373, 29., 30., 30.34, 32.):
        h = math.radians(angle)
        arm = -route.cable(h)[1]
        demand = static_load(sim, h)
        # Negative leverage cannot aid lift. Let the cable go slack in that case.
        limits = {s.sku: s.rate*s.travel_mm*max(0., arm)/2000 for s in SPRINGS}
        rows.append(dict(H_deg=angle, demand_Nm=demand, stall_Nm=stall,
                         arm_mm=arm, servo_Nm=servo_limit(sim, h), max_assistance_Nm=limits))
    return rows


def optimistic_limit(route, sim, spring):
    """Per-angle upper bound allowing the marked stroke even if the slider cannot fit."""
    def margin(h):
        aid = -route.cable(h)[1]*spring.rate*spring.travel_mm/2000
        return servo_limit(sim, h) + aid - static_load(sim, h)

    return math.degrees(zero(margin, 0., route.turnover))


def load_boundaries(route, sim):
    """Last zero of the mean torque margin before the cable goes over center.

    This is a necessary load test, not an achievable endpoint. Even at zero
    speed a poorly loaded corner can saturate before average torque does.
    """
    results = []
    stall = float(sim.stall[0])
    for coil in SPRINGS:
        for compression in (10., 20., 40.):
            takeup = 2*(compression + route.seat - coil.free_mm + route.extension(math.pi/6))

            def margin(h, servo=False):
                test = route.evaluate(h, coil, takeup)
                require(min(test[k] for k in ('cap_gap_mm', 'compression_mm', 'marked_margin_mm',
                                              'slider_margin_mm')) > 0, 'invalid taut load point')
                return (servo_limit(sim, h) if servo else stall) + test['support_Nm'] - static_load(sim, h)

            grid = np.linspace(0., route.turnover, 61)
            values = np.array([margin(h) for h in grid])
            require(values[0] > 0 and values[-1] < 0 and
                    np.count_nonzero(np.diff(values >= 0)) == 1, 'ambiguous torque boundary')
            angle = zero(margin, 0., route.turnover)
            upper = zero(lambda h: margin(h, True), 0., route.turnover)
            require(upper <= angle+1.e-8, 'servo exceeds motor limit')
            results.append(dict(sku=coil.sku, setting_at_30_mm=compression,
                                takeup_mm=takeup, mean_stall_boundary_deg=math.degrees(angle),
                                mean_servo_boundary_deg=math.degrees(upper),
                                mean_servo_deficit_Nm=-margin(math.pi/6, True),
                                mean_deficit_Nm=-margin(math.pi/6),
                                required_arm_mm=2000*(static_load(sim, math.pi/6)-stall)
                                                / (coil.rate*compression)))
    return results


class EndOfTravel(Exception):
    """The plant has crossed a geometric boundary before the next control tick."""


class CablePlant(ContactProbe):
    """Replace only the V4 cosine assistance, retaining its original actuator model."""

    def __init__(self, data, trial, profile, route, spring, compression):
        require(0 <= compression <= spring.travel_mm, 'invalid compression hypothesis')
        self.route, self.coil = route, spring
        # Specify the sensitivity at H=30 deg, not the exported zero pose.
        self.takeup = 2*(compression + route.seat - spring.free_mm +
                         route.extension(math.pi/6))
        self.zero_mm = route.cable(0.)[0]
        super().__init__(data, trial, profile)

    def reset(self, seed=None):
        self.min_x, self.max_x = math.inf, -math.inf
        return super().reset(seed)

    def _measure_gears(self):
        super()._measure_gears()
        self._check_travel()

    def observe(self, plant, index):
        self._check_travel()
        return super().observe(plant, index)

    def _check_travel(self):
        h = math.pi-self.d.qpos[self.hq]
        if h.min() < -1.e-10 or h.max() > math.pi/3+1.e-10:
            self.low[0] = min(self.low[0], h.min())
            self.high[0] = max(self.high[0], h.max())
            raise EndOfTravel('folded range')

    def support(self, q):
        torques = []
        for angle in q:
            length, slope = self.route.cable(math.pi-angle)
            x = self.coil.free_mm-self.route.seat + (self.takeup+length-self.zero_mm)/2
            self.min_x = min(self.min_x, x)
            self.max_x = max(self.max_x, x)
            # q = pi-H. A tensile cable contributes F_spring * dL/dH / 2.
            torques.append(max(0., x)*self.coil.rate*slope/2000)
        return np.array(torques)


def experiment(lib, data, route, spring, compression, force, step, *, interval=False):
    trial = Trial(force_N=force, physics_s=max(step, .0005))
    profile = Profile(force_N=force, delay_ms=2 if force else 0)
    sim = CablePlant(data, trial, profile, route, spring, compression)
    refine_contact(sim, step)
    setup = dict(sku=spring.sku, setting_at_30_mm=compression, takeup_mm=sim.takeup,
                 step_ms=step*1000, requested_pulse_N=force)
    try:
        stats, rows = run(lib, trial, 'lqr', plant=sim,
                          interval_supported=sim.interval_supported if interval else None)
    except EndOfTravel:
        # End at the first sampled crossing. No extrapolation or stop stiffness.
        return dict(**setup, status='range exit', time_s=sim.d.time,
                    height_at_exit_mm=1000*sim.d.qpos[2], hip_deg=sim.travel()['hip_deg'],
                    compression_mm=[sim.min_x, sim.max_x], peak_relation_rad=sim.peak_residual,
                    pulse_observed=bool(force and sim.tick >= HOLD),
                    low_load=events(np.array(sim.samples_N), sim.substeps) if sim.samples_N else [])
    del stats['host']
    if stats['veto']:
        sim.observe(sim, 0)
    loads = np.array(sim.samples_N)
    require(np.allclose(loads[::sim.substeps].min(axis=1),
                        [r['min_wheel_N'] for r in rows[BEGIN+RENEW:]]),
            'tick and inner-step loads disagree')
    require(sim.peak_residual < 1e-4 and 0 < sim.min_x <= sim.max_x < spring.travel_mm,
            'outside the ideal loaded spring or gear model')
    mean_height = (np.mean([row['height_mm'] for row in rows[HOLD-40:HOLD]])
                   if len(rows) >= HOLD else None)
    return dict(**setup, status='veto' if stats['veto'] else 'completed',
                pulse_observed=any(r['force_N'] for r in rows),
                baseline_height_mm=mean_height, compression_mm=[sim.min_x, sim.max_x],
                hip_deg=sim.travel()['hip_deg'], min_substep_N=float(loads.min()),
                low_load=events(loads, sim.substeps), peak_relation_rad=sim.peak_residual,
                **stats)


def report(chassis, dynamic):
    route, plate, _ = measure(chassis, dynamic)
    data = corner_data(dynamic, 'belt')
    probe = FourCorner(data, Trial(), Profile())
    lib = compile_host()
    results = [experiment(lib, data, route, spring, x, force, step)
               for step in (.001, .0005) for spring in SPRINGS
               for x in (10., 20., 40.) for force in (0., 150., 400.)]
    optimistic = {s.sku: optimistic_limit(route, probe, s) for s in SPRINGS}
    return dict(marked_stroke_servo_bound_deg=optimistic,
                boundaries=load_boundaries(route, probe),
                scope='Sensitivity only. Front-right law replicated on all V4 mounts.',
                mass_kg=float(np.sum(probe.m.body_mass)), geometry=screen(route, plate),
                wrap=wrap_check(route), static=support_screen(route, probe), trials=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('chassis', type=Path)
    parser.add_argument('dynamic', type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.chassis, args.dynamic), indent=2, allow_nan=False))
