"""python -B test_ride_height.py checks simulated ride offsets in mm and vetoes.

No data files, hardware or physical acceptance limits. Outputs unittest results.
"""
import unittest

from ride_height import HOLD, RENEW, TARGETS, compile_host, score, setpoint, trial


class HeightChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = compile_host()
        cls.step, cls.trace = trial(cls.lib, {}, ramp=False)

    def test_goals_change_only_at_host_updates(self):
        for ramp in (False, True):
            values = [setpoint(i, ramp) for i in range(HOLD*len(TARGETS))]
            self.assertEqual(values[HOLD-1::HOLD], list(TARGETS))
            for i, (x, y) in enumerate(zip(values, values[1:]), 1):
                if x != y:
                    self.assertEqual(i % RENEW, 0)
                    self.assertLessEqual(abs(x-y), .800001 if ramp else 4.)

    def test_step_both_ways_and_neutral_return(self):
        self.assertIsNone(self.step['veto'])
        self.assertEqual(len(self.step['holds']), len(TARGETS))
        for h in self.step['holds'][1:]:
            self.assertLess(abs(h['incremental_error_mm']), .1)
            self.assertIsNotNone(h['settled_ms'])
            self.assertGreater(h['min_wheel_N'], 1.)

    def test_ramp_limits_nominal_overshoot(self):
        ramp, _ = trial(self.lib, {}, ramp=True)
        self.assertIsNone(ramp['veto'])
        for a, b in zip(self.step['holds'][1:], ramp['holds'][1:]):
            self.assertLess(b['overshoot_mm'], a['overshoot_mm'])
            self.assertLess(abs(b['incremental_error_mm']), .1)

    def test_sag_cannot_be_hidden_by_good_incremental_tracking(self):
        weak, _ = trial(self.lib, {'spring_scale': .9}, ramp=True)
        self.assertIsNone(weak['veto'])
        self.assertLess(weak['holds'][0]['z_from_reset_mm'], -4.)
        self.assertLess(abs(weak['holds'][1]['incremental_error_mm']), .25)

    def test_incomplete_or_inhibited_run_cannot_score(self):
        interrupted, rows = trial(self.lib, {}, ramp=True, loss_tick=HOLD+RENEW)
        self.assertEqual(interrupted['veto'], {'tick': HOLD+RENEW, 'reason': 'support'})
        self.assertEqual(interrupted['holds'], [])
        for trace in (rows, self.trace[1:], self.trace[::-1]):
            with self.assertRaises(ValueError):
                score(trace)
        changed = list(self.trace)
        changed[HOLD] = dict(changed[HOLD], valid=0)
        with self.assertRaises(ValueError):
            score(changed)


if __name__ == '__main__':
    unittest.main()
