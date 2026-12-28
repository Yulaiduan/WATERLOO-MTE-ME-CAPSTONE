"""python -B system_replay.py runs the second offline P0 integration.
A scripted host and virtual drive polls feed the C supervisor at 200 Hz.
Outputs SI CSVs and JSON under results/system. Synthetic timing, no device I/O.
"""
from dataclasses import replace
import json
import math
import numpy as np

from bridge import HERE
from bus_timing import schedule
from exercise import exercise
from guarded_link import GuardedLink
from imu_selector import Report, Selector
from mock_drives import MockDrives
from state_estimation import aligned
from supervisor import Supervisor
from wheel_control import WheelControl


def gyro_report(frame, tick):
    """Encode tilt without yaw, retaining body rate. The fixture uses body axes."""
    x, y, z = frame.up
    w = math.sqrt(max(0., (1.+z)/2.))
    if w < .5 or not np.isfinite([x,y,z,*frame.gyro]).all():
        return Report(frame.imu_time, tick, tick, 0)
    q14 = tuple(round(v*16384) for v in (y/(2*w), -x/(2*w), 0., w))
    g10 = tuple(round(v*1024) for v in frame.gyro)
    if any(not -32768 <= v <= 32767 for v in (*q14, *g10)):
        return Report(frame.imu_time, tick, tick, 0)
    return Report(frame.imu_time, tick, tick, int(frame.imu_ok == 1), q14, g10)


class OfflineSystem:
    """A clean boot per run. Timestamps model budgets, not a physical bus."""
    def __init__(self, mode='baseline', disturbance=None):
        self.link = GuardedLink(boot=1)
        self.drives = MockDrives()
        self.sweep = schedule()
        self.imu = Selector()
        self.local = Supervisor()
        self.wheels = WheelControl(mode)
        self.tick = 0
        if disturbance not in (None, 'lost_poll', 'missed_report', 'old_at_finish',
                               'overrun', 'drive_fault', 'unknown_support'):
            raise ValueError('Unknown disturbance')
        self.disturbance = disturbance

    @property
    def state(self):
        return self.local.state

    def step(self, frame, goal):
        tick = self.tick
        self.tick += 1
        fault = self.disturbance if tick == 220 else None
        packets = list(self.sweep.frames(self.drives, frame))
        if fault == 'lost_poll':
            packets.pop()
        elif fault == 'drive_fault':
            packets[0] = replace(packets[0], fault=True)
        data = self.drives.step(frame, packets)
        if fault == 'unknown_support':
            data.supported = 0
        if fault != 'missed_report':
            self.imu.push(gyro_report(frame, tick))
        observation = aligned(self.imu.take(data), np.eye(3))
        received = self.link.roundtrip_goal(goal, now_us=tick*5000)
        runtime = {'overrun': 5000, 'old_at_finish': 2001}.get(fault, 800)
        result = self.local.step(observation, received, finished_us=frame.now+runtime)
        # The external correction is only for the simulated plant. Keep the
        # supervisor's in-memory publication intact and preserve all vetoes.
        adjusted = self.wheels.update(result.wheel, observation.wheels, valid=result.valid)
        if result.valid:
            result.wheel[:] = adjusted
        return result


def run(case, dt=.001, mode='baseline', disturbance=None, log=None):
    stack = OfflineSystem(mode, disturbance)
    summary = exercise(None, case, loop=stack, status_adapter=stack.link.roundtrip_status,
                       step=dt, log=log)
    return dict(summary, mode=mode, disturbance=disturbance)


def main():
    folder = HERE / 'results' / 'system'
    folder.mkdir(parents=True, exist_ok=True)
    results = []
    for case in ('drive', 'reverse', 'pulse', 'strip', 'turn', 'turn_right',
                 'link_loss', 'imu_loss', 'encoder_loss', 'release', 'stick_loss', 'stop'):
        turn = case in ('turn', 'turn_right')
        for dt in ((.001, .0005) if turn or case == 'strip' else (.001,)):
            for mode in (('baseline', 'pi') if turn else ('baseline',)):
                tag = f'{case}_{int(dt*1e6)}us_{mode}'
                row = run(case, dt, mode, log=folder / (tag+'.csv'))
                results.append(row)
                print(tag, round(row['turn_deg'],3), row['fault'])
    (folder/'report.json').write_text(json.dumps(results, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
