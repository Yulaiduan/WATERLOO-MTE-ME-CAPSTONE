"""Run python -B -m unittest test_command_delivery for offline two-bus checks.

Inspect microsecond arrival times, substep gating and fault latching in V4.
These tests use synthetic frames and clocks, with no physical drive protocol.
"""
from dataclasses import replace
import unittest

import numpy as np

from bridge import Sample
from command_delivery import Delivery, Publication, transmit
from system_replay import OfflineSystem, run
from sim.plant import NEUTRAL, Plant


class TimedBatches(unittest.TestCase):
    p = Publication(5000, 5800, 10000, 5000, 2000)

    def test_boundaries(self):
        nominal = transmit(self.p)
        self.assertIsNone(nominal.fault)
        self.assertEqual(nominal.ends, (59288, 60576, 61864, 63152)*2)
        self.assertEqual(transmit(self.p, wait_us=684).last, 69992)
        too_late = transmit(self.p, wait_us=685)
        self.assertEqual((too_late.fault, too_late.ends), ('last_imu', ()))
        self.assertEqual(transmit(replace(self.p, encoder=1315)).fault, 'last_encoder')
        self.assertEqual(transmit(replace(self.p, expiry=6315)).fault, 'last_withdrawn')
        self.assertEqual(transmit(self.p, wait_us=1201).fault, 'start_imu')

    def test_unexpected_delay_affects_one_bus_only(self):
        b = transmit(self.p, wheel_pause_us=684)
        self.assertEqual(b.ends[:4], transmit(self.p).ends[:4])
        self.assertEqual(b.ends[-1], 69992)
        late = transmit(self.p, wheel_pause_us=685)
        self.assertEqual(late.fault, 'partial_last_imu')
        self.assertEqual(late.ends, b.ends[:6])
        self.assertEqual(transmit(self.p, drop_last=True).ends, transmit(self.p).ends[:7])

    def test_bad_inputs(self):
        for delay in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                transmit(self.p, wheel_pause_us=delay)
        for field in [dict(ready=4999), dict(imu=5001), dict(encoder=5001)]:
            with self.assertRaises(ValueError):
                transmit(replace(self.p, **field))
        with self.assertRaises(ValueError):
            Delivery('surprise')

    def test_sample_from_prior_substep_only(self):
        stack = OfflineSystem(delivery='nominal')
        d = stack.delivery
        sim = Plant('stand')
        self.assertEqual(d.packets(stack.sweep, stack.drives, Sample(now=0)), [])
        sim.step(NEUTRAL, admit_substep=d.substep)
        expected = tuple(d.capture.q)
        frame = Sample(now=5000, encoder_id=1, encoders_ok=1)
        frame.q[:] = (3.,)*4  # A different value at dispatch cannot leak into this poll.
        packets = d.packets(stack.sweep, stack.drives, frame)
        self.assertEqual({f.stamp_us for f in packets}, {2000})
        self.assertEqual(tuple(stack.drives.step(frame, packets).q), expected)
        self.assertEqual(d.packets(stack.sweep, stack.drives, frame), [])
        sim.step(NEUTRAL, admit_substep=d.substep)
        self.assertEqual(d.packets(stack.sweep, stack.drives, Sample(now=8999)), [])

    def test_no_actuation_before_commit_or_after_expiry(self):
        sim = Plant('stand', physics_dt=.0005)
        d = Delivery('nominal')
        d.commit, d.deadline, d.withdraw_us = 13152, 30000, 5000
        cmd = np.r_[NEUTRAL[:4], [.1]*4]
        targets = []

        def observe(plant, i):
            targets.append(plant.target[-1])
            return d.substep(plant, i)

        sim.step(cmd, admit_substep=observe)
        self.assertEqual(targets[:4], [0.]*4)
        self.assertGreater(targets[4], 0.)
        self.assertLess(targets[7], targets[6])
        self.assertEqual(d.first_apply, 1500)
        self.assertEqual(d.timeout, 30000)

    def test_timer_does_not_need_another_controller_call(self):
        sim = Plant('stand')
        d = Delivery('nominal')
        d.commit, d.deadline, d.withdraw_us = 13152, 73152, 5000
        sim.step(NEUTRAL, admit_substep=d.substep)
        self.assertIsNone(d.timeout)
        self.assertFalse(d.substep(sim, 0))  # The C slot expired at 5 ms.
        self.assertFalse(d.substep(sim, 3))  # Endpoints independently time out.
        self.assertEqual(d.timeout, 73152)
        self.assertIsNone(d.commit)

    def test_healthy_and_delayed(self):
        for dt, case, first, age in [(.001,'nominal',242000,1315.2),
                                     (.0005,'nominal',241500,1315.2),
                                     (.0005,'wait_400',242000,1715.2)]:
            with self.subTest(dt=dt, case=case):
                row = run('drive', dt, delivery=case)
                self.assertIsNone(row['fault'])
                d = row['delivery']
                self.assertEqual((d['completed'], d['frames']), (952, 7616))
                self.assertEqual(d['first_apply_us'], first)
                self.assertAlmostEqual(d['max_imu_us'], age)
                self.assertAlmostEqual(d['max_encoder_us'], age+3000)
                self.assertIsNone(d['endpoint_timeout_us'])

    def test_standing_comparison(self):
        # At 0.5 ms the 400 us delay moves the first eligible substep by
        # one integration interval. Both runs deliver every batch.
        for case, key, expected in [
                ('pulse', 'peak_tilt_deg', [3.232, 3.618, 4.158]),
                ('height', 'height_change_mm', [3.902, 3.384, 2.974])]:
            for name, value in zip((None, 'nominal', 'wait_400'), expected):
                with self.subTest(case=case, delivery=name):
                    row = run(case, .0005, delivery=name)
                    self.assertIsNone(row['fault'])
                    if name:
                        self.assertEqual(row['delivery']['completed'], 552)
                    self.assertAlmostEqual(row[key], value, delta=.02)

    def test_faults_and_independent_timers(self):
        for case, cause, partial, lock in [
            ('wait_685','last_imu',0,None), ('arbitration','partial_last_imu',6,None),
            ('partial','partial_missing',7,None), ('restart','restart',0,None),
            ('silence','silence',0,1101001), ('stall','stall',0,1105000)]:
            with self.subTest(case=case):
                row = run('drive', delivery=case)
                self.assertEqual(row['fault']['tick'], 220)
                self.assertEqual(row['requests_after_veto'], 0)
                d = row['delivery']
                self.assertEqual(d['failure']['cause'], cause)
                self.assertEqual(d['completed'], 172)
                self.assertEqual(d['frames'], 8*172+partial)
                self.assertEqual(d['timer_lock_us'], lock)
                self.assertEqual(d['endpoint_timeout_us'], 1102315.2)

    def test_timing_preserves_controller_vetoes(self):
        for fault, reason in [('unknown_support','support'), ('lost_poll','encoder'),
                              ('old_at_finish','imu'), ('drive_fault','drive_fault')]:
            with self.subTest(fault=fault):
                row = run('drive', delivery='nominal', disturbance=fault)
                self.assertEqual(row['fault'], dict(tick=220, reason=reason))
                self.assertEqual(row['delivery']['frames'], 8*172)
                self.assertEqual(row['requests_after_veto'], 0)


if __name__ == '__main__':
    unittest.main()
