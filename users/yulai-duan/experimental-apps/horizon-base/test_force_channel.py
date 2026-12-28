"""Run python -B -m unittest test_force_channel. Check time in µs, force in N,
and simulated 5 ms vetoes. These synthetic checks do not verify physical sensors.
"""
import unittest

import numpy as np

from force_channel import Monitor, Packet, Plates, Profile
from force_replay import PlateTrial, predict, record, score, PROFILES
from system_replay import run


class ChannelTests(unittest.TestCase):
    def test_bad_timestamp_or_data_latches_unknown(self):
        for bad in (Packet(1, 18.), Packet(0, 18.), Packet(3, 18.), Packet(2, np.nan)):
            m = Monitor()
            self.assertEqual(m.classify(0, 10), 'unknown')
            m.receive(Packet(1, 20.), 1)
            m.receive(bad, 2)
            m.receive(Packet(3, 20.), 3)
            self.assertEqual(m.classify(3, 10), 'unknown')

    def test_age_budget_and_threshold(self):
        m = Monitor()
        m.receive(Packet(0, 10.), 1000)
        self.assertEqual(m.classify(3000, 10.), 'low')
        self.assertEqual(m.classify(3000, 9.), 'loaded')
        self.assertEqual(m.classify(3001, 9.), 'unknown')
        self.assertEqual(m.classify(3000, np.nan), 'unknown')

    def test_unchanged_code_with_new_stamps(self):
        m = Monitor()
        for i in range(11):
            m.receive(Packet(1000*i, 170.), 1000*i)
            self.assertEqual(m.classify(1000*i, 10.), 'loaded' if i < 10 else 'unknown')

    def test_transport_and_response_are_causal(self):
        bank = Plates(2, Profile(delay_us=2000, noise_N=0))
        bank.sample(0, [180.]*4)
        bank.sample(1000, [0.]*4)
        self.assertEqual(bank.poll(1999)[2], 'unknown')
        self.assertEqual(bank.poll(2000)[2], 'loaded')
        bank.sample(2000, [0.]*4)
        bank.poll(3000)
        self.assertEqual(bank.receivers[2].last.newtons, 180.)
        bank.poll(4000)
        self.assertAlmostEqual(bank.receivers[2].last.newtons, 180/np.e, delta=.051)

    def test_bad_profile_and_missing_samples(self):
        for args in (dict(delay_us=0), dict(fault='bad'), dict(noise_N=-1), dict(bias_N=np.inf)):
            with self.assertRaises(ValueError):
                Profile(**args)
        for t, f in ((1000, [100]*4), (0, [10]*3), (0, [np.nan]*4)):
            with self.assertRaises(ValueError):
                Plates(1).sample(t, f)

    def test_abrupt_loss_delay_and_short_gaps(self):
        for onset in range(10, 15):
            force = np.full((60, 4), 180.)
            force[onset:onset+20, 0] = 0.
            states = predict(force, 0, Profile(noise_N=0.))
            first = (np.flatnonzero(states[:, 0] == 'low')[0]+1)*5
            self.assertLessEqual(4, first-onset)
            self.assertLessEqual(first-onset, 8)
        force[onset+1:, 0] = 180.
        self.assertFalse((predict(force, 0, PROFILES['nominal']) == 'low').any())

    def test_invalid_lift_and_labels(self):
        with self.assertRaises(ValueError):
            PlateTrial(0, 'nominal', np.nan)
        with self.assertRaises(ValueError):
            score(np.full((2, 4), 'not_set'), np.ones((2, 4)))

    def test_scoring_does_not_credit_unknown_or_a_late_alarm(self):
        labels = np.full((6, 4), 180.)
        labels[[0, 1, 3, 5], 0] = 0.
        states = np.full(labels.shape, 'loaded', dtype='U7')
        states[[1, 4], 0] = 'low'
        states[5, 0] = 'unknown'
        self.assertEqual(score(states, labels),
                         dict(loss_ticks=4, false_low=1, unknown_loaded=0, unknown_loss=1,
                              missed_ticks=3, false_loaded=2, delays_ms=[5, None, None]))

    def test_all_corners_both_steps(self):
        for step in (.001, .0005):
            for corner in range(4):
                with self.subTest(step=step, corner=corner):
                    f, labels = record(step, corner, 200 if corner < 2 else 240)
                    np.testing.assert_allclose(f[5::5], labels, atol=1e-7, rtol=0)
                    self.assertTrue((np.delete(labels, corner, axis=1) > 1.).all())
                    results = {k: score(predict(f, corner, p), labels)
                               for k, p in PROFILES.items()}
                    nominal = results['nominal']
                    self.assertEqual(nominal['loss_ticks'], 51 if corner < 2 else 52)
                    self.assertEqual(nominal['missed_ticks'], 0)
                    self.assertEqual(nominal['delays_ms'], [0])
                    self.assertEqual(results['bias']['false_loaded'], nominal['loss_ticks'])
                    for key in ('stale', 'drop', 'repeat', 'stuck'):
                        self.assertEqual(results[key]['unknown_loss'], nominal['loss_ticks'])
                        self.assertEqual(results[key]['false_loaded'], 0)

    def test_rear_200_N_is_loaded(self):
        for corner in (2, 3):
            f, labels = record(.001, corner, 200)
            self.assertGreater(labels.min(), 13.)
            self.assertTrue((predict(f, corner, PROFILES['nominal']) == 'loaded').all())


class CombinedTests(unittest.TestCase):
    def test_stale_start_never_arms(self):
        r = run('height', delivery='nominal', plates=PlateTrial(0, 'stale', 0))
        self.assertEqual(r['fault']['reason'], 'support')
        self.assertEqual((r['active'], r['delivery']['frames']), (0, 0))

    def test_timed_height_and_loss(self):
        for profile, lift, veto in [('nominal', 0, None), ('nominal', 200, 273),
                                    ('drop', 0, 261), ('stuck', 0, 262),
                                    ('repeat', 0, 261), ('bias', 200, 276)]:
            with self.subTest(profile=profile, lift=lift):
                r = run('height', delivery='nominal', plates=PlateTrial(0, profile, lift))
                if veto is None:
                    self.assertIsNone(r['fault'])
                    self.assertEqual(r['delivery']['completed'], 552)
                    continue
                self.assertEqual(r['fault'], dict(tick=veto, reason='support'))
                self.assertEqual(r['requests_after_veto'], 0)
                self.assertEqual(r['delivery']['frames'], 8*(veto-48))
                event = r['plates']['first_scored_veto']
                if profile == 'bias':
                    self.assertIsNone(event)
                    self.assertEqual(r['plates']['first_loss_tick'], veto)
                else:
                    self.assertEqual(event['tick'], veto)
                    self.assertEqual(event['states'][0], 'low' if lift else 'unknown')


if __name__ == '__main__':
    unittest.main()
