"""Run python -B -m cad.assembly_steering CORNER.zip on a trusted V126-format corner.

JSON scores paired steering and straight trials (s, m/s, N, N m and rad/s).
The virtual wheel-side V4 servo bypasses the input shaft. No motor sizing,
measured contact law, real drive commands or changes to the reference plant.
"""
import argparse
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import mujoco as mj
import numpy as np

from cad.assembly_import import require
from cad.assembly_trials import FourCorner, Profile, Trial, corner_data
from drive_probe import DT, NAMES, compile_host, summary, trace
from steering_budget import END, START, budget, geometry
from steering_load import LoadProbe


class Rolling(LoadProbe):
    """Use the zero-pulse FourCorner build with the matched V4 contact probe."""

    def __init__(self, data, step):
        self.data = data
        super().__init__(step, 'elliptic', lateral=.7, ratio=1)
        offset = (self.d.xpos[self.wheels] - self.d.xpos[self.base]) @ self.d.xmat[self.base].reshape(3, 3)
        track, length = geometry()
        require(np.allclose(offset[:, :2], np.array([[1, -1], [-1, -1], [1, 1], [-1, 1]])
                            * [track/2, length/2], rtol=0., atol=1e-6), 'Unexpected V4 wheel positions')

    def _build(self):
        corner = FourCorner(self.data, Trial(force_N=0., physics_s=self.dt),
                            Profile(force_N=0., delay_ms=0))
        require(corner.p == self.p, 'Different servo or geometry settings')
        return corner.m, corner.initial_pose

    def reset(self, seed=None):
        self.rates = []
        self.reaction_error = 0.
        return super().reset(seed)

    def _sense(self):
        obs = super()._sense()
        if START <= self.tick < END:
            d = self.d
            self.rates.append(np.array([[d.joint(n+'_'+s).qvel[0] for n in NAMES]
                                        for s in ('input', 'shaft', 'hip', 'spin')] + [self.spin()]))
            # LoadProbe reports contact reaction minus total constraint force.
            # Here the new gear constraints also apply a generalized spin force.
            require(d.ne == 12, 'Missing gear or guide constraint')
            f = np.zeros(d.nefc)
            f[:d.ne] = d.efc_force[:d.ne]
            gear = np.zeros(self.m.nv)
            mj.mj_mulJacTVec(self.m, d, gear, f)
            error = self.load_samples[-1][:, 7] + gear[self.w]
            self.reaction_error = max(self.reaction_error, float(np.max(abs(error))))
        return obs


def shafts(mode, rates):
    """Check both solved shaft rates independently using V4 hip and spin DOFs."""
    require(mode in ('cad', 'belt'), 'Unknown shaft mode')
    a = np.asarray(rates)
    require(a.shape == (END-START, 5, 4) and np.isfinite(a).all(), 'Incomplete shaft trace')
    drive, shaft, hip, spin, wheel = a.transpose(1, 0, 2)
    expected = (-.75*spin, 1.5*spin) if mode == 'cad' else (3*(hip-spin), 2*hip-1.5*spin)
    error = float(np.max(abs(np.subtract((drive, shaft), expected))))
    require(error < 1e-4, 'Input or intermediate shaft rate disagrees with the coupling')
    return dict(mean_input_rad_s=float(drive.mean()), mean_shaft_rad_s=float(shaft.mean()),
                mean_wheel_rad_s=float(wheel.mean()), peak_shaft_error_rad_s=error)


def score(sim, rows, direction, mode):
    """Keep support vetoes visible and omit every score after any veto."""
    require(direction in (-1, 0, 1), 'Unknown turn')
    require(len(rows) == round(3/DT), 'Incomplete three-second trace')
    result = budget(rows, *geometry())
    window = result['window']
    if window is None:
        return result
    loads = np.asarray(sim.load_samples)
    require(loads.shape == (END-START, 4, 9) and np.isfinite(loads).all(),
            'Incomplete wheel contact record')
    require(sim.reaction_error < 1e-7, 'Unexpected wheel reaction')
    require(sim.clips == 0, 'Clipped wheel response')
    signs = (window['desired_rad_s'], window['actual_rad_s'], window['delivered_delta_m_s'])
    require(all(x*direction > 0 if direction else abs(x) < 1e-6 for x in signs),
            'Inconsistent steering direction or straight drift')
    motion = summary(rows)['window']
    window.update(shafts(mode, sim.rates), mean_rim_m_s=motion['mean_wheel_m_s'],
                  mean_abs_wheel_torque_Nm=motion['mean_abs_torque_Nm'],
                  drive_yaw_Nm=motion['drive_yaw_Nm'], lateral_yaw_Nm=motion['lateral_yaw_Nm'],
                  min_normal_N=float(loads[:, :, 0].min()),
                  max_reaction_error_Nm=sim.reaction_error)
    return result


def trial(lib, data, step, direction, mode):
    sim = Rolling(data, step)
    rows = trace(lib, step, direction, 'elliptic', probe=lambda *_: sim)
    result = score(sim, rows, direction, mode)
    result.update(mode=mode, step_ms=1000*step, direction=direction,
                  mass_kg=float(sim.m.body_mass.sum()), wheel_clips=sim.clips)
    return result


def report(path):
    data = {m: corner_data(path, m) for m in ('cad', 'belt')}
    require(data['cad'][2] == data['belt'][2], 'Archive changed between modes')
    lib = compile_host()
    runs = [trial(lib, values, step, turn, mode) for mode, values in data.items()
            for step in (.0005, .001) for turn in (1, -1, 0)]
    return dict(sha256=data['cad'][2], actuation='simulated wheel-side V4', window_s=[1, 2],
                vetoes=sum(r['window'] is None for r in runs), runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    try:
        result = report(args.archive)
        print(json.dumps(result, indent=2, allow_nan=False))
        return int(result['vetoes'] > 0)
    except (ValueError, KeyError, OSError, BadZipFile, ParseError, RuntimeError, np.linalg.LinAlgError) as exc:
        print(json.dumps(dict(status='blocked', reason=str(exc))))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
