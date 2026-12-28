"""Run python -B test_release_control.py to verify the offline release comparison.

Synthetic counts, Q14/Q10 reports and microsecond faults exercise C decisions
and summary bounds. No recordings, hardware timing checks or motor output.
"""
from io import BytesIO
import unittest

import numpy as np

from release_control import compare, fixture, timeline


def synchronous(n=60):
    data = fixture(n)
    data['end'] = np.arange(n)*5000
    data['tag'] = np.zeros(n, dtype=int)
    return data


class ReleaseTests(unittest.TestCase):
    def test_identical_releases_give_identical_results(self):
        data = synchronous()
        stream = BytesIO()
        np.savez(stream, **data)
        stream.seek(0)
        with np.load(stream, allow_pickle=False) as recorded:
            result = compare(recorded)
        row = result['read_completion']
        self.assertEqual(row, result['periodic'])
        self.assertEqual(row['valid_publications'], 44)
        self.assertEqual(row['first_valid_us'], 80800)
        self.assertEqual(row['last_valid_us'], 295800)
        self.assertEqual(row['max_published_encoder_age_us'], 3800)
        self.assertEqual(row['min_publish_gap_us'], 5000)
        self.assertEqual(row['max_publish_gap_us'], 5000)
        self.assertIsNone(row['first_lock'])

    def test_drift_and_latched_immediate_age_veto(self):
        result = compare(fixture())
        fixed, read = result['periodic'], result['read_completion']
        self.assertEqual(fixed['stream_faults'], 0)
        self.assertGreater(fixed['superseded'], 0)
        self.assertEqual(fixed['fresh_imu_would_expire'], 668)
        self.assertEqual(fixed['session_locks'], {'imu': 1})
        self.assertEqual(fixed['first_lock'], dict(at_us=1005800, source='finish', reason='imu'))
        self.assertEqual(fixed['valid_publications'], 185)
        self.assertEqual(read['valid_publications'], 3983)
        self.assertEqual(read['max_published_imu_age_us'], 800)
        self.assertEqual(read['max_published_encoder_age_us'], 4799)
        self.assertEqual((read['min_publish_gap_us'], read['max_publish_gap_us']), (4994, 4995))
        self.assertEqual(read['publish_gaps_outside_4_to_6ms'], 0)
        self.assertIsNone(read['first_lock'])

    def test_ages_at_publication(self):
        for policy in ('read_completion', 'periodic'):
            with self.subTest(policy=policy):
                row = compare(synchronous(), compute_us=2000)[policy]
                self.assertEqual(row['valid_publications'], 44)
                self.assertEqual(row['max_published_imu_age_us'], 2000)
                self.assertEqual(row['max_published_encoder_age_us'], 5000)
                for fault, age, reason in [('stale_imu', 2001, 'imu'), ('stale_encoder', 800, 'encoder')]:
                    row = compare(synchronous(), fault=fault)[policy]
                    self.assertEqual(row['first_lock'], dict(at_us=120000+age, source='finish', reason=reason))
                    self.assertEqual(row['last_valid_us'], 115800)
                    self.assertEqual(row[f'fresh_{reason}_would_expire'], 1)

    def test_event_timer_enforces_spacing(self):
        for gap in (3999, 4000, 5000, 5001, 5173, 6000, 6001):
            with self.subTest(gap=gap):
                data = synchronous()
                data['end'][24:] += gap-5000
                row = compare(data)['read_completion']
                if 4000 <= gap <= 6000:
                    self.assertIsNone(row['first_lock'])
                    self.assertEqual(row['valid_publications'], 44)
                    self.assertEqual(row['early_timer_withdrawals'], int(gap > 5000))
                    self.assertEqual(row['temporary_withdrawals'], int(gap > 5000))
                    self.assertEqual(row['max_temporary_pause_us'], gap-5000+800 if gap > 5000 else None)
                else:
                    self.assertEqual(row['release_gaps_outside_4_to_6ms'], 1)
                    self.assertEqual(row['last_valid_us'], 115800)
                    self.assertEqual(row['first_lock']['reason'], 'cycle')
                    self.assertEqual(row['first_lock']['source'], 'timer' if gap > 6000 else 'dispatch')

    def test_report_loss_then_deliberate_neutral_and_hold(self):
        data = synchronous()
        data['tag'][24] = 1
        result = compare(data)
        self.assertEqual(result['periodic']['first_lock'], dict(at_us=120000, source='dispatch', reason='imu'))
        read = result['read_completion']
        self.assertEqual(read['first_lock'], dict(at_us=121001, source='timer', reason='cycle'))
        self.assertEqual(read['stream_faults'], 1)
        self.assertEqual(read['early_timer_withdrawals'], 1)
        self.assertEqual(read['last_valid_us'], 115800)
        resumed = compare(data, rearm_us=200000)
        for policy in ('read_completion', 'periodic'):
            row = resumed[policy]
            self.assertEqual(row['valid_publications'], 20)
            self.assertEqual(row['max_publish_gap_us'], 240800-115800)
            self.assertEqual(row['temporary_withdrawals'], 0)
            self.assertEqual(row['publish_gaps_outside_4_to_6ms'], 1)

    def test_timer_runs_without_another_sensor_event(self):
        data = synchronous()
        data['tag'][24:] = 1
        row = compare(data)['read_completion']
        self.assertEqual(row['releases'], 24)
        self.assertEqual(row['last_valid_us'], 115800)
        self.assertEqual(row['first_lock']['at_us'], 121001)
        tail = row['silence_after_last_release_us']
        self.assertEqual(tail[5000], dict(valid=False, mode='run', reason='ok', withdrew=True))
        self.assertEqual(tail[6001], dict(valid=False, mode='locked', reason='cycle', withdrew=False))
        data['tag'][:] = 1
        absent = compare(data)
        self.assertEqual(absent['read_completion']['releases'], 0)
        self.assertEqual(absent['periodic']['valid_publications'], 0)

    def test_abandoned_or_overlapping_work_cannot_publish(self):
        for gap in (5000, 4900):
            data = synchronous()
            data['end'][25:] += gap-5000
            row = compare(data, fault='abandon')['read_completion']
            self.assertEqual(row['last_valid_us'], 115800)
            self.assertEqual(row['first_lock']['at_us'], 120000+gap)
            self.assertEqual(row['first_lock']['source'], 'timer' if gap == 5000 else 'dispatch')
        row = compare(synchronous(), compute_us=5000)['read_completion']
        self.assertEqual(row['first_lock'], dict(at_us=45000, source='timer', reason='cycle'))
        self.assertEqual(row['valid_publications'], 0)

    def test_drive_and_support_vetoes(self):
        late = compare(synchronous(), fault='late_drive', rearm_us=200000)
        latched = compare(synchronous(), fault='drive_fault', rearm_us=200000)
        unknown = compare(synchronous(), supported=False)
        for policy in ('periodic', 'read_completion'):
            self.assertEqual(late[policy]['bad_drive_batches'], 1)
            self.assertEqual(late[policy]['first_lock'], dict(at_us=120000, source='dispatch', reason='encoder'))
            self.assertEqual(late[policy]['max_publish_gap_us'], 125000)
            self.assertEqual(latched[policy]['session_locks'], {'drive_fault': 1})
            self.assertEqual(latched[policy]['last_valid_us'], 115800)
            self.assertEqual(unknown[policy]['valid_publications'], 0)
            self.assertEqual(unknown[policy]['silence_after_last_release_us'][5000]['reason'], 'support')

    def test_counter_and_attitude_faults_reach_c_checks(self):
        for key in ('packet', 'count', 'q14'):
            data = synchronous()
            data[key][24] = 0
            row = compare(data)['read_completion']
            self.assertGreater(row['stream_faults'], 0)
            self.assertEqual(row['session_locks'], {'imu': 1})
        data = synchronous()
        data['q14'][24] = (16384, 0, 0, 0)  # Unit quaternion, inverted chassis.
        row = compare(data)['read_completion']
        self.assertEqual(row['stream_faults'], 0)
        self.assertEqual(row['session_locks'], {'imu': 1})

    def test_delayed_fractional_read_not_visible_early(self):
        data = synchronous()
        data['scale'] = .1
        data['end'] = 10**18 + 10*data['end']
        data['end'][24] += 1
        result = compare(data)
        self.assertEqual(result['periodic']['first_lock']['at_us'], 120000)
        self.assertEqual(result['read_completion']['max_published_imu_age_us'], 801)
        self.assertIsNone(result['read_completion']['first_lock'])

    def test_reject_ambiguous_or_malformed_input(self):
        for key, value in [('scale', 0), ('scale', np.nan), ('scale', .00001),
                           ('end', [0, 5000, 5000]), ('end', [0, 5000, 2**31]),
                           ('tag', [0, -1, 0]), ('packet', [0, 256, 1]),
                           ('g10', np.zeros((3, 4), dtype=int))]:
            data = synchronous(3)
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                timeline(data)
        for arg in [dict(compute_us=-1), dict(compute_us=5001), dict(supported=None),
                    dict(rearm_us=1), dict(fault='unexpected')]:
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                compare(synchronous(3), **arg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
