"""Run python -B -m unittest test_receiver_emulator for the two-bus emulator.

Synthetic timing in microseconds and ten ticks per µs. Checks application
events and timeouts only, without a real drive or command protocol.
"""
import unittest

import numpy as np

from receiver_emulator import CHANNELS, FAULTS, POLICIES, WAITS, Receiver, peak_window, trial
from report_clock import fixture


class Emulation(unittest.TestCase):
    def test_all_slots_both_buses_and_each_policy(self):
        for w in WAITS:
            for p in POLICIES:
                for f in FAULTS:
                    for i in range(len(CHANNELS)):
                        with self.subTest(wait=w, policy=p, fault=f, index=i):
                            r = trial(w, policy=p, fault=f, target=i)
                            grant = f == 'none' or p == 'wire'
                            updates = 7 if f == 'reject' else 8
                            self.assertEqual(r['received'], [8, 8, 8 if grant else 0])
                            self.assertEqual(r['accepted'], [8, updates, updates if grant else 0])
                            self.assertEqual(r['activated'][1], 0 if p == 'group' and updates == 7 else updates)
                            self.assertEqual(r['activated'][2], updates if grant else 0)
                            self.assertEqual(r['matching_b_echoes'], 8 if f == 'none' else 7)
                            self.assertEqual(r['inhibit_after_b_read_us'] is None, grant)
                            self.assertEqual(r['discarded_late'], int(f == 'late'))

    def test_order_switch_matches_watchdog_calculation(self):
        for w, signed in zip(WAITS, (-13.6, -.6, .4, 269.4), strict=True):
            for index in (0, 4):
                r = trial(w, target=index)
                self.assertEqual(r['last_b_activation_minus_target_expiry_us'], signed)
                self.assertEqual(r['expiry_spread_us'], 6000+signed)
            self.assertEqual(trial(w, target=7)['last_b_activation_minus_target_expiry_us'], w-800)

    def test_mismatch_stops_future_grants_only(self):
        wire, echo, group = [trial(683, policy=p) for p in POLICIES]
        self.assertEqual([r['expiry_spread_us'] for r in (wire, echo, group)], [10586.4, 6269.4, 0])
        self.assertEqual(group['activated'], [8, 0, 0])
        self.assertEqual(echo['activated'], [8, 7, 0])

    def test_echo_time_and_missing_reply_deadline(self):
        for poll in (2000, 2250):
            for i, slot in enumerate((3416, 6832, 10248, 13664)):
                for f in ('reject', 'stale', 'old_session'):
                    result = trial(400, poll_us=poll, target=i, fault=f)
                    self.assertEqual(result['inhibit_after_b_read_us'], (10*poll+slot)/10)
                for f in ('late', 'missing'):
                    result = trial(400, poll_us=poll, target=i, fault=f)
                    self.assertEqual(result['inhibit_after_b_read_us'], poll+2000)
                    self.assertEqual(result['activated'], [8, 8, 0])

    def test_expiry_wins_ties_and_neutral_must_change_session(self):
        d = Receiver()
        self.assertFalse(d.accept(1, 1))
        self.assertTrue(d.neutral(1))
        self.assertFalse(d.accept(1, 2))
        self.assertTrue(d.accept(1, 1))
        deadline = d.activate(10)
        self.assertFalse(d.accept(1, 1))
        self.assertFalse(d.expire(deadline-1))
        self.assertTrue(d.expire(deadline))
        self.assertFalse(d.accept(1, 2))
        self.assertFalse(d.neutral(1))
        self.assertTrue(d.neutral(2))
        self.assertEqual(d.active, 0)
        self.assertFalse(d.accept(1, 1))
        self.assertTrue(d.accept(2, 1))
        d.activate(deadline+10)
        self.assertEqual(d.active, 1)

    def test_public_clock_selects_eligible_triple(self):
        data = fixture(60)
        data['end'] = np.arange(60)*5000
        data['end'][40:] += 200
        window = peak_window(data)
        self.assertEqual([p.read for p in window], [195000, 200200, 205200])
        self.assertEqual(trial(414, window=window), trial(414))
        data['tag'] = np.zeros(60, dtype=int)
        data['tag'][24] = 1
        with self.assertRaisesRegex(ValueError, 'lock'):
            peak_window(data)

    def test_late_valid_sequence_with_and_without_age_gate(self):
        for slot in (3, 7):
            for gate in (False, True):
                def apply(ticks):
                    return trial(683, fault='none', target=slot, payload_ticks=ticks, gate_on_apply=gate)
                tied = apply(18)
                self.assertEqual(tied['payload']['wire_us'], 1998.2)
                self.assertEqual(tied['payload']['application_us'], 2000)
                self.assertEqual(tied['activated'], [8, 8, 8])
                late = apply(19)
                self.assertEqual(late['payload']['age_fault'], 'imu')
                self.assertEqual(late['payload']['application_us'], 2000.1)
                self.assertEqual(late['received'][1], 8)
                self.assertEqual(late['matching_b_echoes'], 7 if gate else 8)
                self.assertEqual(late['activated'], [8, 7, 0] if gate else [8, 8, 8])

    def test_previous_expiry_preempts_application_even_without_age_gate(self):
        last = trial(683, fault='none', target=3, payload_ticks=1169)
        self.assertEqual(last['payload']['application_us'], 2115.1)
        self.assertEqual(last['activated'], [8, 8, 8])
        for gate in (False, True):
            tied = trial(683, fault='none', target=3, payload_ticks=1170, gate_on_apply=gate)
            self.assertEqual(tied['payload']['previous_expiry_us'], 2115.2)
            self.assertEqual(tied['payload']['blocked_by'], 'expiry')
            self.assertEqual(tied['activated'], [8, 7, 0])
        with self.assertRaisesRegex(ValueError, 'before polling'):
            trial(683, fault='none', target=3, payload_ticks=2518)

    def test_invalid_trials_and_unadmitted_grants(self):
        for kw in (dict(target=8), dict(target=-1), dict(target=True), dict(policy='other'),
                   dict(fault='other'), dict(poll_us=1900), dict(window=())):
            with self.assertRaises(ValueError):
                trial(400, **kw)
        for w in (-1, True, 685):
            with self.assertRaises(ValueError):
                trial(w)
        with self.assertRaisesRegex(ValueError, 'encoder'):
            trial(683, poll_us=2000)
