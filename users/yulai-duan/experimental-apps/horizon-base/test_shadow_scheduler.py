"""python -B test_shadow_scheduler.py runs synthetic clock and fault replays.

Inputs are microseconds and bridge SI samples. Tests inspect the decision log
and compare its bytes to the direct C loop. No MCU or live clock is involved.
"""
import unittest

from bridge import (Loop, compile_host, command, sample, RIDE, REASONS,
                    IDLE, READY, RUN, LOCKED, RELEASE)
from shadow_scheduler import ShadowLoop


def frame(i, now=None):
    now = 5000 * i if now is None else now
    a = sample(i, up=(0, 0, 1), gyro=(0, 0, 0), q=(RIDE,) * 4, dq=(0,) * 4,
               wheels=(0,) * 4, supported=True, valid=True, stamp=now)
    a.now = now
    return a


class TestScheduler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()

    def start(self, boot=1, first_us=None):
        self.loop = ShadowLoop(boot, first_us=first_us)
        self.direct = Loop(self.lib, boot)

    def check(self, a, goal=None, **timing):
        d = self.loop.step(a, goal, **timing)
        ref = type(a).from_buffer_copy(a)
        ref.now = timing.get('now_us', a.now)
        self.assertEqual(bytes(d), bytes(self.direct.step(ref, goal)))
        self.assertEqual(bytes(self.loop.state), bytes(self.direct.state))
        if not d.valid:
            self.assertFalse(any([*d.hip, *d.wheel]))
        return d

    def locked(self, d, reason):
        self.assertEqual((d.mode, REASONS[d.reason], d.valid, d.accepted),
                         (LOCKED, reason, 0, 0))

    def running(self):
        self.start()
        self.assertEqual(self.check(frame(0)).mode, IDLE)
        self.assertEqual(self.check(frame(1), command(5000, 1)).mode, READY)
        self.assertTrue(self.check(frame(2), command(10000, 2, .2)).valid)

    def test_200_hz_polling_and_25_hz_goals(self):
        self.start(first_us=0)
        log = []
        for i in range(400):
            release = i * 5000
            self.assertFalse(self.loop.due(release - 1))
            now = release + (0, 1000, 0, 300)[i % 4]
            self.assertTrue(self.loop.due(now))
            a = frame(i, now)
            a.gyro[0] = .001 * i
            goal = None
            if i and i % 8 == 0:
                goal = command(release, i // 8, .2 if i > 8 else 0)
            self.check(a, goal)
            self.assertFalse(self.loop.due(now))
            self.assertEqual(self.loop.next_us, release + 5000)
            log.append(self.loop.last)
        self.assertEqual(sum(r.decision.valid for r in log), 384)
        self.assertEqual(sum(r.decision.accepted for r in log), 49)
        self.assertEqual(sum(r.skipped for r in log), 0)
        self.assertFalse(any(r.timed for r in log))

    def test_cadence_edges_and_no_catch_up(self):
        for elapsed in [3999, 4000, 6000, 6001, 15750]:
            with self.subTest(elapsed_us=elapsed):
                self.running()
                d = self.check(frame(3, 10000 + elapsed))
                if 4000 <= elapsed <= 6000:
                    self.assertTrue(d.valid)
                else:
                    self.locked(d, 'cycle')
                lost = 2 if elapsed == 15750 else 0
                self.assertEqual(self.loop.last.skipped, lost)
                self.assertEqual(self.loop.last.due_us, 15000 + 5000 * lost)
                self.assertEqual(self.loop.next_us, 20000 + 5000 * lost)
                self.assertFalse(self.loop.due(10000 + elapsed))

    def test_missing_and_frozen_inputs(self):
        self.running()
        self.locked(self.loop.step(None, now_us=15000), 'imu')
        for field, value, why in [('imu_id', 2, 'imu'), ('encoder_id', 2, 'encoder'),
                                  ('imu_time', 10000, 'imu'), ('encoder_time', 9999, 'encoder'),
                                  ('stop', 1, 'stop'), ('fault', 1, 'drive_fault'),
                                  ('supported', 0, 'support')]:
            with self.subTest(field=field):
                self.running()
                a = frame(3)
                setattr(a, field, value)
                self.locked(self.check(a), why)
                self.assertFalse(self.check(frame(4)).valid)
        self.running()
        old = frame(2)
        self.locked(self.check(old, now_us=15000), 'imu')
        self.assertEqual(old.now, 10000)

    def test_exact_lease_expiry_and_recovery(self):
        self.running()
        for i in range(3, 22):
            self.assertTrue(self.check(frame(i)).valid)
        self.locked(self.check(frame(22), command(110000, 3, .3)), 'lease')
        self.locked(self.check(frame(23), command(115000, 4, .3)), 'goal')
        self.check(frame(24))
        self.locked(self.check(frame(25), command(125000, 1)), 'goal')
        self.check(frame(26))
        ready = self.check(frame(27), command(135000, 1, session=2))
        self.assertEqual((ready.mode, ready.valid), (READY, 0))
        self.assertTrue(self.check(frame(28), command(140000, 2, .2, session=2)).valid)

    def test_dropped_goals_and_release(self):
        self.running()
        for i in range(3, 19):
            g = command(90000, 4, .2) if i == 18 else None
            self.assertTrue(self.check(frame(i), g).valid)
        self.locked(self.check(frame(19), command(95000, 5, mode=RELEASE)), 'release')
        self.assertFalse(self.check(frame(20)).valid)
        self.running()
        for i in range(3, 23):
            d = self.check(frame(i))
        self.locked(d, 'lease')

    def test_reboot_rejects_previous_boot_even_at_identical_time(self):
        self.running()
        self.start(boot=2)
        self.assertEqual(self.check(frame(0)).mode, IDLE)
        self.locked(self.check(frame(1), command(5000, 1)), 'goal')
        self.locked(self.check(frame(2), command(10000, 2, .2)), 'goal')
        self.check(frame(3))
        self.assertEqual(self.check(frame(4), command(20000, 1, boot=2)).mode, READY)
        self.assertEqual(self.check(frame(5), command(25000, 2, .1, boot=2)).mode, RUN)

    def test_wrap_of_clock_and_feedback_counters(self):
        start = 2**32 - 12500
        self.start(first_us=start)
        for i in range(23):
            now = start + i * 5000
            self.assertFalse(self.loop.due(now - 1))
            self.assertTrue(self.loop.due(now))
            g = command(now, i, .1 if i == 2 else 0) if i in (1, 2) else None
            d = self.check(frame(2**32 - 3 + i, now), g)
            self.assertEqual(self.loop.last.skipped, 0)
            self.assertEqual(self.loop.last.due_us, now % 2**32)
            self.assertEqual(d.valid, 2 <= i < 22)
        self.locked(d, 'lease')

    def test_completion_budget_is_separate_from_start_jitter(self):
        origin = 2**32 - 2500
        self.start(first_us=origin)
        for i, runtime in enumerate([3999, 4000, 4001]):
            now = origin + 5000 * i + 1000
            self.check(frame(i, now), finished_us=now + runtime)
            r = self.loop.last
            self.assertEqual((r.skipped, r.timed, r.runtime_us, r.deadline_missed),
                             (0, 1, runtime, runtime >= 4000))
        self.check(frame(3, origin + 16000))
        self.assertFalse(self.loop.last.timed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
