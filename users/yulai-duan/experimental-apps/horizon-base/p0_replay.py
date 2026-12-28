"""python -B p0_replay.py runs the combined motor-off P0 path.
Write simulated 5 ms SI traces and summaries under results/p0. Support comes
from the simulated contacts. Timing and transport are synthetic. No device I/O.
"""
from dataclasses import replace
import json

import numpy as np

from bridge import HERE
from exercise import exercise
from mock_drives import MockDrives, roundtrip_goal, roundtrip_status
from shadow_scheduler import ShadowLoop
from state_estimation import aligned


class SimulatedStack:
    """Reproduce a known sensor mount and inject at most one fault after startup."""
    # Body X = -sensor Y, body Y = sensor X. Only a test transform.
    mount = np.array([[0., -1, 0], [1., 0, 0], [0, 0, 1.]])

    def __init__(self, fault=None):
        if fault not in (None, 'missing', 'stale', 'fault', 'old_imu', 'support_unknown'):
            raise ValueError('Unsupported injection')
        self.drives = MockDrives()
        self.local = ShadowLoop()
        self.fault = fault

    @property
    def state(self):
        return self.local.state

    def step(self, frame, goal):
        packet = list(self.drives.frames(frame))
        inject = self.fault if frame.now == 220*5000 else None
        if inject == 'missing':
            packet.pop()
        elif inject == 'stale':
            packet[0] = replace(packet[0], stamp_us=frame.now-5001)
        elif inject == 'fault':
            packet[4] = replace(packet[4], fault=True)
        sensor = self.drives.step(frame, packet)
        sensor.up[:] = self.mount.T @ frame.up
        sensor.gyro[:] = self.mount.T @ frame.gyro
        if inject == 'old_imu':
            sensor.imu_time = frame.now-2001
        elif inject == 'support_unknown':
            sensor.supported = 2
        obs = aligned(sensor, self.mount)
        if not self.local.due(obs.now):
            raise RuntimeError("Unexpected early event in the nominal exercise")
        return self.local.step(obs, roundtrip_goal(goal))


def main():
    folder = HERE / 'results' / 'p0'
    folder.mkdir(parents=True, exist_ok=True)
    reports = []
    for case in ('drive', 'reverse', 'pulse', 'turn', 'turn_right', 'strip', 'link_loss',
                 'imu_loss', 'encoder_loss', 'release', 'stick_loss', 'stop'):
        steps = (.001, .0005) if case in ('turn', 'turn_right', 'strip') else (.001,)
        for step in steps:
            label = f'{case}_{round(step*1e6)}us'
            row = exercise(None, case, loop=SimulatedStack(), status_adapter=roundtrip_status,
                           step=step, log=folder / (label+'.csv'))
            reports.append(row)
            print(label, 'yaw_deg', round(row['turn_deg'], 3), 'veto', row['fault'])
    (folder / 'report.json').write_text(json.dumps(reports, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
