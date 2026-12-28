"""python -B test_bus_timing.py checks synthetic polling budgets (µs) and B1/C vetoes.
All measurements are supplied by the test fixture. No physical transport.
"""
import unittest

from bridge import Loop, REASONS, RIDE, command, compile_host, sample
from bus_timing import schedule, screen
from mock_drives import MASK, MockDrives


def observation(tick):
    return sample(tick, up=(0., 0., 1.), gyro=(0.,)*3, q=(RIDE,)*4,
                  dq=(0.,)*4, wheels=(0.,)*4, supported=True, valid=True, stamp=tick*5000)


class TimingTests(unittest.TestCase):
    def test_wire_only_and_equal_turnaround(self):
        for buses, wire, total in [(1, 1932.8, 2732.8), (2, 966.4, 1366.4)]:
            self.assertEqual(schedule(buses=buses, turnaround_us=(0,)*8).elapsed_us, wire)
            self.assertEqual(schedule(buses=buses).elapsed_us, total)
        self.assertEqual(schedule(retries=(0,)*7+(1,)).elapsed_us, 1708.)

    def test_deadline_boundary_and_veto(self):
        # Five full transactions on the wheel bus at 158.4 us mean turnaround
        # give exactly 2 ms. One more microsecond delays the last reply.
        lib = compile_host()
        for extra in (0, 1):
            delays = (100,)*4 + (160+extra, 158, 158, 158)
            plan = schedule(turnaround_us=delays, retries=(0,)*7+(1,))
            self.assertEqual(plan.elapsed_us, 2000+extra)
            drives, loop = MockDrives(), Loop(lib)
            for tick in range(5):
                obs = observation(tick)
                batch = plan if tick == 3 else schedule()
                frames = batch.frames(drives, obs)
                state = drives.step(obs, frames)
                goal = command(obs.now, tick, .15 if tick == 2 else 0.) if tick in (1,2) else None
                decision = loop.step(state, goal)
                if tick == 2:
                    self.assertTrue(decision.valid)
                if tick == 3:
                    self.assertEqual(len(frames), 8-extra)
                    self.assertEqual(state.encoders_ok, 1-extra)
                    if extra:
                        self.assertEqual(REASONS[decision.reason], 'encoder')
                if tick >= 3:
                    self.assertEqual(decision.valid, 1-extra)
                    if extra:
                        self.assertFalse(any([*decision.wheel, *decision.hip]))

    def test_oldest_timestamp_across_wrap(self):
        obs, drives = observation(0), MockDrives()
        frames = schedule().frames(drives, obs)
        self.assertEqual(frames[0].stamp_us, frames[4].stamp_us)
        self.assertEqual((obs.now-frames[3].stamp_us) & MASK, 976)
        out = drives.step(obs, reversed(frames))
        self.assertTrue(out.encoders_ok)
        self.assertEqual((obs.now-out.encoder_time) & MASK, 2000)
        obs = observation(1)
        obs.encoder_time = (obs.now-5001) & MASK
        stale = drives.step(obs, schedule().frames(drives, obs))
        self.assertEqual((stale.encoders_ok, drives.reason), (0, 'timestamp'))

    def test_seeded_turnaround(self):
        for retry in (False, True):
            self.assertEqual(screen(2, 2000, retry=retry, cycles=50)['incomplete'], 0)
            self.assertEqual(screen(1, 2000, retry=retry, cycles=50)['incomplete'], 50)
            self.assertEqual(screen(1, 4000, retry=retry, cycles=50)['incomplete'], 0)

    def test_reject_invalid_schedule(self):
        for args in [dict(retries=(-1,)*8), dict(turnaround_us=(0,)*7),
                     dict(buses=3), dict(budget_us=5001), dict(budget_us=0)]:
            with self.assertRaises(ValueError):
                schedule(**args)


if __name__ == '__main__':
    unittest.main()
