"""python -B test_supervisor.py. Synthetic MCU timing and motor-off F2 output checks.
Times in microseconds, bridge data in SI. This code never accesses a board.
"""
import unittest

from bridge import LOCKED, READY, REASONS, RUN, command
from shadow_scheduler import ShadowLoop
from supervisor import Supervisor
from test_shadow_scheduler import frame


class SupervisorTests(unittest.TestCase):
    def running(self, *, start=0, late=0, guard=0):
        s = Supervisor(first_us=start, guard_periods=guard)
        now = start + late
        s.step(frame(0, now))
        self.assertEqual(s.step(frame(1, now+5000), command(now, 1)).mode, READY)
        self.assertTrue(s.step(frame(2, now+10000), command(now+5000, 2, .2)).valid)
        return s

    def blocked(self, d, reason):
        self.assertEqual((d.mode, REASONS[d.reason], d.valid, d.accepted),
                         (LOCKED, reason, 0, 0))
        self.assertFalse(any([*d.hip, *d.wheel]))

    def test_f1_parity_across_clock_wrap_and_jitter(self):
        start = 2**32-40001
        s = Supervisor(first_us=start)
        direct = ShadowLoop(first_us=start)
        valid, accepted = 0, 0
        for i in range(400):
            due = start+5000*i
            now = due+(0, 1000, 0, 300)[i % 4]
            self.assertFalse(s.due(due-1))
            self.assertTrue(s.due(now))
            a = frame(i, now)
            g = command(due, i//8, .2 if i > 8 else 0) if i and i % 8 == 0 else None
            d = s.step(a, g, finished_us=now+500)
            self.assertEqual(bytes(d), bytes(direct.step(a, g)))
            self.assertEqual(bytes(s.state), bytes(direct.state))
            accepted += d.accepted
            valid += d.valid
        self.assertEqual((valid, accepted), (384, 49))

    def test_deadline_and_published_candidate_are_distinct(self):
        for start in (0, 2**32-15000):
            for elapsed in (999, 1000, 1001):
                s = self.running(start=start, late=4000)
                now = start+19000
                ticket = s.begin(frame(3, now))
                self.assertTrue(s.last.decision.valid)
                self.assertFalse(s.published.valid)
                d = s.finish(ticket, now+elapsed)
                self.assertEqual(s.last.runtime_us, elapsed)
                self.assertEqual(s.last.deadline_missed, elapsed >= 1000)
                if elapsed < 1000:
                    self.assertTrue(d.valid)
                else:
                    self.blocked(d, 'cycle')
                    self.assertTrue(s.last.decision.valid)

    def test_watchdog_with_no_dispatch(self):
        s = self.running()
        self.assertTrue(s.watchdog(14999).valid)
        for now in (15000, 16000):
            d = s.watchdog(now)
            self.assertFalse(d.valid)
            self.assertEqual(d.mode, RUN)
        self.blocked(s.watchdog(16001), 'cycle')
        self.blocked(s.step(frame(3, 16001), command(16001, 3, .2)), 'cycle')
        s = self.running()
        self.assertTrue(s.step(frame(3, 16000)).valid)

    def test_abandoned_computation(self):
        s = self.running()
        ticket = s.begin(frame(3))
        self.assertFalse(s.watchdog(19999).valid)
        self.blocked(s.watchdog(20000), 'cycle')
        self.blocked(s.finish(ticket, 20001), 'state')
        self.assertFalse(s.step(frame(4, 20005)).valid)

    def test_mismatched_completion_fails_closed(self):
        for failure in ('wrong', 'twice', 'overlap', 'previous_boot', 'overflow'):
            with self.subTest(failure=failure):
                s = self.running()
                t = s.begin(frame(3))
                if failure == 'twice':
                    self.assertTrue(s.finish(t, 15100).valid)
                if failure == 'wrong':
                    t += 1
                if failure == 'overflow':
                    t += 2**64
                if failure == 'overlap':
                    self.assertEqual(s.begin(frame(4)), 0)
                    self.blocked(s.published, 'cycle')
                if failure == 'previous_boot':
                    s.reboot(2)
                    self.assertNotEqual(s.begin(frame(0)), t)
                self.blocked(s.finish(t, 15200), 'state')

    def test_invalid_boot_and_clock_order_require_new_boot(self):
        for boot in (0, 1, 2**32+2, -1, True):
            s = self.running()
            with self.assertRaises(ValueError):
                s.reboot(boot)
            self.blocked(s.published, 'state')
            self.blocked(s.step(frame(3)), 'state')
            s.reboot(2)
            with self.assertRaises(ValueError):
                s.reboot(1)
        s = self.running()
        self.blocked(s.step(frame(3), finished_us=14999), 'state')
        self.blocked(s.step(frame(4)), 'state')
        s.reboot(2)
        s.step(frame(0))
        self.blocked(s.step(frame(1), command(5000, 1)), 'goal')
        s.step(frame(2))
        self.assertEqual(s.step(frame(3), command(15000, 1, boot=2)).mode, READY)
        self.assertTrue(s.step(frame(4), command(20000, 2, .2, boot=2)).valid)

    def test_lease_expiry_while_finishing(self):
        # Renewal arrived 1 ms after the nominal slot. Lease ends at 111 ms.
        for elapsed in (999, 1000):
            s = self.running(late=1000)
            for i in range(3, 22):
                self.assertTrue(s.step(frame(i)).valid)
            d = s.step(frame(22), finished_us=110000+elapsed)
            if elapsed == 999:
                self.assertTrue(d.valid)
                self.blocked(s.watchdog(111000), 'lease')
            else:
                self.blocked(d, 'lease')

    def test_guard_count_and_exact_renewal_cutoff(self):
        for guard in (0, 1, 2):
            for start in (0, 2**32-110000):
                s = self.running(start=start, guard=guard)
                for i in range(3, 22-guard):
                    self.assertTrue(s.step(frame(i, start+5000*i)).valid)
                i = 22-guard
                d = s.step(frame(i, start+5000*i))
                self.blocked(d, 'lease')
                self.assertEqual(s.state.last-s.state.accepted & 0xffffffff,
                                 100000-5000*guard)
        s = self.running()
        for i in range(3, 22):
            s.step(frame(i))
        self.blocked(s.step(frame(22), command(110000, 3, .2)), 'lease')
        with self.assertRaises(ValueError):
            Supervisor(guard_periods=3)

    def test_sensor_ages_at_completion(self):
        for field, limit, reason in [('imu_time', 2000, 'imu'),
                                     ('encoder_time', 5000, 'encoder')]:
            for elapsed in (1000, 1001):
                s = self.running()
                a = frame(3)
                setattr(a, field, 15000-limit+1000)
                d = s.step(a, finished_us=15000+elapsed)
                self.assertTrue(s.last.decision.valid)
                if elapsed == 1000:
                    self.assertTrue(d.valid)
                else:
                    self.blocked(d, reason)

    def test_stale_frozen_or_missing_feedback(self):
        for field, value, reason in [('imu_id', 2, 'imu'), ('encoder_id', 2, 'encoder'),
                                     ('encoder_time', 10000, 'encoder'),
                                     ('imu_time', 12999, 'imu'),
                                     ('encoder_time', 15001, 'encoder'),
                                     ('stop', 1, 'stop'), ('supported', 0, 'support')]:
            s = self.running()
            a = frame(3)
            setattr(a, field, value)
            self.blocked(s.step(a), reason)
        s = self.running()
        self.blocked(s.step(None, now_us=15000), 'imu')

    def test_only_deliberate_reentry(self):
        s = self.running()
        self.blocked(s.step(frame(3), finished_us=20000), 'cycle')
        self.assertFalse(s.step(frame(4)).valid)
        self.blocked(s.step(frame(5), command(25000, 3, .2)), 'goal')
        self.assertFalse(s.step(frame(6)).valid)
        self.blocked(s.step(frame(7), command(35000, 1)), 'goal')
        self.assertFalse(s.step(frame(8)).valid)
        self.assertEqual(s.step(frame(9), command(45000, 1, session=2)).mode, READY)
        self.assertTrue(s.step(frame(10), command(50000, 2, .2, session=2)).valid)

    def test_early_and_skipped_releases(self):
        self.blocked(self.running().step(frame(3, 14999)), 'cycle')
        s = self.running(late=4999)
        self.blocked(s.step(frame(3, 20000)), 'cycle')
        self.assertEqual(s.last.skipped, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
