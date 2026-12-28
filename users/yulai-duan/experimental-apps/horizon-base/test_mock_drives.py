"""Run python -B test_mock_drives.py for B1 mock feedback and host-loop tests.
Synthetic inputs in rad, rad/s, m/s and MCU microseconds. The pass/fail result
checks software conversions and vetoes only, without a drive or transport.
"""
from dataclasses import replace
import math
import unittest
from unittest.mock import patch

from bridge import LOCKED, READY, REASONS, RIDE, Loop, command, compile_host, sample
from mock_drives import (CORNERS, MASK, Calibration, MockDrives,
                         roundtrip_goal, roundtrip_status)
from operator_input import Operator, Status, Stick


def observation(tick):
    return sample(tick, up=(0., 0., 1.), gyro=(.1, 0., 0.),
                  q=(RIDE, 2.4, 2.5, 2.8), dq=(1., -1., 3., -4.),
                  wheels=(.1, .3, -.2, -.4), supported=True, valid=True, stamp=tick*5000)


class FeedbackTest(unittest.TestCase):
    def test_reordered_channels_preserve_non_drive_state(self):
        obs = observation(1)
        obs.supported = 0
        obs.stop = 1
        obs.imu_time -= 300
        before = bytes(obs)
        bus = MockDrives()
        out = bus.step(obs, reversed(bus.frames(obs)))
        self.assertIsNot(out, obs)
        self.assertEqual(bytes(out), before)
        self.assertEqual(bytes(obs), before)

    def test_one_reversed_encoder_and_independent_raw_measurements(self):
        cal = {leg: Calibration() for leg in CORNERS}
        cal['FR'] = Calibration(hip_zero_rad=1., hip_ratio=4., wheel_sign=-1,
                                wheel_ratio=5., radius_m=.1)
        bus = MockDrives(calibration=cal)
        obs = observation(0)
        frames = list(bus.frames(obs))
        self.assertEqual([frames[i].channel for i in (1, 5)], ['hip.FR', 'wheel.FR'])
        self.assertAlmostEqual(frames[5].rate_rad_s, -15., places=5)
        frames[1] = replace(frames[1], position_rad=11., rate_rad_s=8.)
        frames[5] = replace(frames[5], rate_rad_s=-20.)
        out = bus.step(obs, frames)
        self.assertTrue(out.encoders_ok)
        self.assertEqual((out.q[1], out.dq[1]), (2.5, 2.))
        self.assertAlmostEqual(out.wheels[1], .4)
        self.assertAlmostEqual(obs.wheels[1], .3)

    def test_bad_calibration(self):
        for params in (dict(hip_sign=0), dict(wheel_sign=True), dict(radius_m=-1),
                       dict(hip_zero_rad=math.nan), dict(wheel_ratio=0)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                Calibration(**params)
        with self.assertRaises(ValueError):
            MockDrives(calibration={})

    def test_oldest_stamp_and_rollover(self):
        obs = observation(0)
        obs.now = obs.encoder_time = 50
        obs.encoder_id = MASK
        bus = MockDrives()
        frames = list(bus.frames(obs))
        frames[-1] = replace(frames[-1], stamp_us=(50-5000) & MASK)
        out = bus.step(obs, frames)
        self.assertTrue(out.encoders_ok)
        self.assertEqual((out.now-out.encoder_time) & MASK, 5000)
        obs.now = obs.encoder_time = 5050
        obs.encoder_id = 0
        self.assertTrue(bus.step(obs).encoders_ok)

    def test_clock_rollover_on_successive_batches(self):
        obs = observation(0)
        obs.now = obs.encoder_time = (-100) & MASK
        bus = MockDrives()
        self.assertTrue(bus.step(obs).encoders_ok)
        obs = observation(1)
        obs.now = obs.encoder_time = 4900
        self.assertTrue(bus.step(obs).encoders_ok)

    def test_rejected_batch_never_leaks_partial_values(self):
        obs = observation(3)
        for change in (dict(sequence=2), dict(stamp_us=9999), dict(stamp_us=15001),
                       dict(ok=False), dict(rate_rad_s=math.inf), dict(rate_rad_s=60.),
                       dict(position_rad=2.), dict(channel='wheel.FL'),
                       dict(channel='wheel.extra'), dict(fault=0), dict(boot=True)):
            with self.subTest(change=change):
                bus = MockDrives()
                frames = list(bus.frames(obs))
                frames[-1] = replace(frames[-1], **change)
                out = bus.step(obs, frames)
                self.assertFalse(out.encoders_ok)
                self.assertEqual([*out.q, *out.dq, *out.wheels], [0.]*12)
        bus = MockDrives()
        self.assertFalse(bus.step(obs, bus.frames(obs)[:-1]).encoders_ok)
        self.assertTrue(bus.step(observation(4)).encoders_ok)

    def test_invalid_source_cannot_be_overridden(self):
        obs = observation(4)
        bus = MockDrives()
        complete = bus.frames(obs)
        obs.encoders_ok = 0
        self.assertFalse(bus.step(obs, complete).encoders_ok)

    def test_duplicate_sequence_gap_and_frozen_sensor(self):
        bus = MockDrives()
        for tick, valid in ((1, True), (1, False), (0, False), (3, False), (4, True)):
            self.assertEqual(bool(bus.step(observation(tick)).encoders_ok), valid)
        obs = observation(5)
        frames = list(bus.frames(obs))
        frames[0] = replace(frames[0], stamp_us=20000)
        self.assertFalse(bus.step(obs, frames).encoders_ok)
        self.assertEqual(bus.reason, 'timestamp')

    def test_fault_or_boot_change_latches(self):
        for change in (dict(fault=True), dict(boot=2)):
            with self.subTest(change=change):
                bus = MockDrives()
                obs = observation(0)
                frames = list(bus.frames(obs))
                frames[0] = replace(frames[0], **change)
                out = bus.step(obs, frames[:-1])
                self.assertTrue(out.fault)
                self.assertFalse(out.encoders_ok)
                self.assertTrue(bus.step(observation(1)).fault)
                new_bus = MockDrives(boot=2)
                self.assertTrue(new_bus.step(observation(0)).encoders_ok)


class MockLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def test_drive_replay_matches_direct_control(self):
        import exercise

        baseline = exercise.exercise(self.lib, 'drive')
        bus = MockDrives()

        def through_mock(*args, **kwargs):
            obs = sample(*args, **kwargs)
            out = bus.step(obs)
            self.assertEqual(bytes(out), bytes(obs))
            return out

        with patch.object(exercise, 'sample', side_effect=through_mock) as adapter:
            replay = exercise.exercise(self.lib, 'drive')
        self.assertEqual(adapter.call_count, 1000)
        self.assertIsNone(replay['fault'])
        self.assertEqual(replay, baseline)

    def test_heartbeat_echo_and_boot_isolation(self):
        bus, loop, host = MockDrives(), Loop(self.lib), Operator(1, 1)
        goals = {}
        for tick in range(10):
            now_ns = 10**12 + tick * 5_000_000
            goal = None
            if tick in (1, 9):
                status = Status(1, tick * 5000, now_ns)
                stick = Stick(tick, now_ns, tick == 9, .5 if tick == 9 else 0., 0., 0.)
                goal = host.read(now_ns, roundtrip_status(status), stick)
                goals[tick] = roundtrip_goal(goal)
                self.assertIsNot(goal, goals[tick])
                self.assertEqual(bytes(goal), bytes(goals[tick]))
                self.assertEqual(goal.echo_us, status.tick_us)
            decision = loop.step(bus.step(observation(tick)), goals.get(tick))
            if tick == 1:
                self.assertEqual(decision.mode, READY)
        self.assertTrue(decision.valid)
        self.assertAlmostEqual(decision.wheel[0], .275)
        self.assertIsNone(roundtrip_goal(None))
        self.assertIsNone(roundtrip_status(None))
        self.assertIsNone(host.read(now_ns, roundtrip_status(Status(2, 0, now_ns)), stick))
        bus, loop = MockDrives(boot=2), Loop(self.lib, boot=2)
        loop.step(bus.step(observation(0)))
        blocked = loop.step(bus.step(observation(1)), goals[1])
        self.assertEqual((blocked.valid, REASONS[blocked.reason]), (0, 'goal'))

    def test_veto_during_motion_and_no_automatic_restart(self):
        for change, reason in ((dict(fault=True), 'drive_fault'), (dict(boot=2), 'drive_fault'),
                               (dict(stamp_us=9999), 'encoder'), (dict(sequence=2), 'encoder'),
                               (dict(channel='hip.FL'), 'encoder')):
            with self.subTest(change=change):
                bus, loop = MockDrives(), Loop(self.lib)
                loop.step(bus.step(observation(0)))
                loop.step(bus.step(observation(1)), command(5000, 1))
                self.assertTrue(loop.step(bus.step(observation(2)), command(10000, 2, .2)).valid)
                obs = observation(3)
                frames = list(bus.frames(obs))
                frames[2] = replace(frames[2], **change)
                d = loop.step(bus.step(obs, frames))
                self.assertEqual((d.mode, d.valid, REASONS[d.reason]), (LOCKED, 0, reason))
                for tick in range(4, 10):
                    self.assertFalse(loop.step(bus.step(observation(tick))).valid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
