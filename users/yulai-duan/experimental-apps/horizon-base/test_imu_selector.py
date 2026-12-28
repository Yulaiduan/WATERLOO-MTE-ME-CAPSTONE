"""python -B test_imu_selector.py. Offline stream selection with µs clocks and Q14/Q10 packets."""
import unittest
import numpy as np

from bridge import Sample, command, compile_host, Loop, REASONS, RIDE
from imu_selector import Report, Selector
from imu_audit import audit, synthetic, on_report
from state_estimation import from_xyzw


def event(index, at, valid=True):
    return Report(at, index, index, valid, (0,0,0,16384), (0,0,0))


class ImuTests(unittest.TestCase):
    def setUp(self):
        self.s = Selector()

    def take(self, now):
        return self.s.take(Sample(now=now, supported=0, imu_ok=True))

    def test_startup_no_reuse_boundary(self):
        self.assertFalse(self.take(0).imu_ok)
        self.s.push(event(1, 5000))
        self.assertFalse(self.take(5001).imu_ok)
        self.s.push(event(2, 10000))
        self.assertTrue(self.take(12000).imu_ok)
        self.assertFalse(self.take(12000).imu_ok)
        self.s.push(event(3, 15000))
        self.assertFalse(self.take(17001).imu_ok)
        self.s.push(event(4, 20000))
        self.assertFalse(self.take(19999).imu_ok)

    def test_counters_and_timer_wrap(self):
        before = 2**32-4900
        self.s.push(event(65534, before-5000))
        self.s.push(event(65535, before))
        self.assertTrue(self.take(before).imu_ok)
        self.s.push(event(65536, 100))
        self.assertTrue(self.take(101).imu_ok)
        self.assertEqual(self.s.stats.faults, 0)

    def test_stream_checks_before_selection(self):
        for fault in ['packet','count','valid','xyzw','time']:
            with self.subTest(fault=fault):
                s = Selector()
                s.push(event(1, 100))
                bad = event(2, 5050)
                if fault == 'packet': bad.packet = 4
                if fault == 'count': bad.count = 4
                if fault == 'valid': bad.valid = 0
                if fault == 'xyzw': bad.xyzw[:] = [0]*4
                if fault == 'time': bad.end_us = 99
                s.push(bad)
                s.push(event(3, 10000))
                self.assertFalse(s.take(Sample(now=10001)).imu_ok)
                self.assertGreater(s.stats.faults, 0)

    def test_two_reports_are_fine_but_one_missing_is_not(self):
        core = Loop(compile_host())
        def run(i, goal=None):
            a = Sample(now=5000*i, encoder_time=5000*i, encoder_id=i, supported=1, encoders_ok=1)
            a.q[:] = (RIDE,)*4
            return core.step(self.s.take(a), goal)
        for i in range(3):
            self.s.push(event(i, i*5000-1600))
            run(i, command(10000, 1) if i==2 else None)
        self.s.push(event(3, 13300))
        self.s.push(event(4, 14900))
        self.assertTrue(run(3, command(15000, 2, .1)).valid)
        self.s.push(event(6, 19900))
        d = run(4)
        self.assertEqual((d.valid, REASONS[d.reason]), (0, 'imu'))
        self.s.push(event(7, 24900))
        self.assertFalse(run(5).valid)

    def test_frame_transform_and_preserved_vetoes(self):
        r = event(8, 5000)
        r.xyzw[:] = (0, -8192, 0, 14189)
        r.gyro[:] = (128, -512, 1024)
        self.s.push(event(7, 0))
        self.s.push(r)
        out = self.s.take(Sample(now=5010, stop=1, fault=1, supported=0))
        up, gyro = from_xyzw(np.array(r.xyzw)/16384, np.array(r.gyro)/1024, np.eye(3))
        np.testing.assert_allclose(out.up, up, atol=1e-6)
        np.testing.assert_allclose(out.gyro, gyro)
        self.assertEqual((out.imu_ok, out.stop, out.fault, out.supported), (1,1,1,0))

    def test_timing_screen(self):
        gaps = on_report(np.array([0,4000,10000,16001]), 1)
        self.assertEqual(gaps['interval_outside_4_to_6ms'], 1)
        self.assertEqual(gaps['overruns_next_report'], 0)
        self.assertEqual(on_report(np.array([0,5000]), 1, 5000)['overruns_next_report'], 1)
        self.assertTrue(on_report(np.array([0,5000]), 1, 2001)['age_over_2ms'])

    def test_fractional_age_and_terminal_silence(self):
        data = dict(due=np.array([0]), decision=np.array([20004]), finish=np.array([21000]),
                    end=np.array([-50000,0]), count=np.array([0,1]), packet=np.array([0,1]),
                    tag=np.array([0,0]), scale=.1)
        row = audit(data, 0, 1)
        self.assertEqual(row['decision_age_over_2ms'], 1)
        self.assertEqual(row['selector_rejections'], 1)
        data.update(end=np.array([-50000, 7]), decision=np.array([20003]))
        self.assertEqual(audit(data, 0, 1)['selector_rejections'], 0)
        data = synthetic(100)
        data['tag'][91:] = 1
        row = audit(data, 0, 100)
        self.assertTrue(row['terminal_timeout'])
        self.assertGreater(row['terminal_silence_us'], 6000)
        self.assertGreater(row['selector_rejections'], 0)

    def test_async_rates_and_drop(self):
        data = synthetic()
        clean = audit(data, 0, 4000)
        self.assertGreater(clean['selected_nonunit'], 0)
        self.assertEqual((clean['stream_faults'], clean['selector_rejections']), (0,0))
        self.assertGreater(clean['finish_age_over_2ms'], 0)
        self.assertGreater(clean['shortest_two_intervals_us'], 8000)
        self.assertEqual(clean['on_report']['interval_outside_4_to_6ms'], 0)
        data['tag'][160] = 1
        dropped = audit(data, 0, 4000)
        self.assertGreater(dropped['selector_rejections'], 0)
        self.assertEqual(dropped['stream_faults'], 1)


if __name__ == '__main__':
    unittest.main()
