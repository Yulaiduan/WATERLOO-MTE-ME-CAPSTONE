"""python -B test_guarded_link.py. Offline B2 queue lifetime in extended MCU microseconds."""
from dataclasses import replace
import unittest

from bridge import command, compile_host
from exercise import exercise
from guarded_link import GuardedLink
from mock_link import MockLink
from operator_input import Status
from shadow_scheduler import ShadowLoop
from test_shadow_scheduler import frame

WRAP = 1 << 32


def packet(link, stamp, seq=1, boot=1):
    status = link.roundtrip_status(Status(boot, stamp, 10**12))
    goal = command(status.tick_us, seq, .2 if seq > 1 else 0., boot=boot)
    return link.capture(goal)


class GuardedLinkTests(unittest.TestCase):
    def test_unseen_pair_after_one_clock_wrap(self):
        # Both statuses are a full wrap old when they reach the simulated MCU.
        # v1 alone sees apparently current echoes at t=10 ms and t=50 ms.
        unguarded, protected = ShadowLoop(), ShadowLoop()
        raw, link = MockLink(), GuardedLink()
        for i in range(11):
            now = WRAP+i*5000
            seq = {2: 1, 10: 2}.get(i)
            bare = checked = None
            if seq:
                stale = command(i*5000, seq, .2 if seq > 1 else 0.)
                bare = raw.roundtrip_goal(stale)
                envelope = packet(link, i*5000, seq)
                checked = link.receive(envelope, now_us=now)
                self.assertIsNone(checked)
            decision = unguarded.step(frame(i, now), bare)
            self.assertFalse(protected.step(frame(i, now), checked).valid)
        self.assertTrue(decision.valid)
        self.assertAlmostEqual(decision.wheel[0], .2)

    def test_old_mail_cannot_replace_new_mail_at_same_low_tick(self):
        link = GuardedLink()
        stale = packet(link, 100)
        packet(link, WRAP//2)
        packet(link, WRAP-1)
        fresh = packet(link, WRAP+100)
        self.assertIsNone(link.receive(stale, now_us=WRAP+100))
        self.assertIsNotNone(link.receive(fresh, now_us=WRAP+101))
        self.assertIsNone(link.receive(fresh, now_us=WRAP+102))

    def test_legitimate_wrap_and_echo_limit(self):
        for age in (-1, 0, 35000, 35001):
            link = GuardedLink()
            sent = WRAP-10000
            e = packet(link, sent)
            self.assertEqual(link.receive(e, now_us=sent+age) is not None, 0 <= age <= 35000)
            status = link.roundtrip_status(Status(1, 30000, 0), sent_us=WRAP+30000)
            self.assertEqual(status.tick_us, 30000)
            self.assertIsNotNone(link.roundtrip_goal(command(30000, 2), now_us=WRAP+31000))

    def test_lost_corrupt_and_superseded(self):
        for mutate in (lambda p: p[:-1], lambda p: bytes([p[0]^1])+p[1:],
                       lambda p: p[:-1]+bytes([p[-1]^1])):
            link = GuardedLink()
            e = packet(link, 0)
            self.assertIsNone(link.receive(replace(e, data=mutate(e.data)), now_us=10))
            self.assertIsNone(link.receive(e, now_us=20))
            skipped = packet(link, 5000)
            self.assertIsNone(link.roundtrip_goal(None, now_us=5500))
            fresh = packet(link, 10000)
            self.assertIsNone(link.receive(skipped, now_us=10500))
            self.assertIsNotNone(link.receive(fresh, now_us=10500))

    def test_boot_epoch_and_bad_clocks(self):
        old = packet(GuardedLink(), 5000)
        link = GuardedLink(boot=2)
        packet(link, 5000, boot=2)
        self.assertIsNone(link.receive(old, now_us=5001))
        self.assertIsNone(link.roundtrip_status(Status(1, 15000, 0)))
        self.assertIsNone(link.roundtrip_status(Status(2, 30000, 0), sent_us=WRAP+30100))
        self.assertIsNone(link.roundtrip_status(Status(2, 5000, 0)))
        e = packet(link, 20000, boot=2)
        with self.assertRaises(ValueError):
            link.receive(e, now_us=0)
        self.assertIsNone(link.receive(e, now_us=20001))
        self.assertIsNone(link.roundtrip_goal(command(20001, 1, boot=2), now_us=20001))

    def test_operator_and_simulation(self):
        link = GuardedLink()
        class Loop(ShadowLoop):
            def step(self, frame, goal=None):
                return super().step(frame, link.roundtrip_goal(goal, now_us=frame.now))

        lib = compile_host()
        for case in ('drive', 'link_loss'):
            link = GuardedLink()
            result = exercise(lib, case, loop=Loop(), status_adapter=link.roundtrip_status)
            self.assertEqual(result, exercise(lib, case))


if __name__ == '__main__':
    unittest.main()
