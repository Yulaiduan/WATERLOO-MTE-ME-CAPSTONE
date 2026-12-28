"""python -B -m unittest -v tests. Offline SI tests of C, V4 adapters and replay.
These do not test an electrical watchdog, bus transport or a loaded firmware image.
"""
import ctypes
import math
import unittest
import numpy as np
from bridge import (Core, Sample, Goal, Decision, Loop, compile_host, command, sample,
                    IDLE, READY, LOCKED, REASONS, RIDE, HOLD, RELEASE)
from exercise import fixture, exercise, design, DT
from operator_input import Stick, Status, Operator


def frame(i, **changes):
    obs=sample(i,up=(0,0,1),gyro=(0,0,0),q=(RIDE,)*4,dq=(0,)*4,wheels=(0,)*4,
               supported=True,valid=True,stamp=i*5000)
    for k,v in changes.items():
        setattr(obs,k,v)
    return obs


class TestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib=compile_host()

    def setUp(self):
        self.loop=Loop(self.lib)

    def armed(self, v=.3, yaw=0., height=0.):
        self.assertEqual(self.loop.step(frame(0)).mode,IDLE)
        ready=self.loop.step(frame(1),command(5000,1))
        self.assertEqual(ready.mode,READY)
        self.assertFalse(ready.valid)
        d=self.loop.step(frame(2),command(10000,2,v,yaw,height))
        self.assertTrue(d.valid)
        return d

    def blocked(self,d,reason):
        self.assertEqual((d.mode,REASONS[d.reason],d.valid),(LOCKED,reason,0))
        self.assertEqual([*d.hip,*d.wheel],[0.]*8)

    def test_abi(self):
        self.assertEqual(list(map(ctypes.sizeof,(Goal,Sample,Core,Decision))),[36,112,56,72])

    def test_no_uncommanded_start(self):
        for i in range(100):
            self.assertFalse(self.loop.step(frame(i)).valid)
        self.blocked(self.loop.step(frame(100),command(500000,2,.3)),'goal')

    def test_neutral_open_and_two_samples(self):
        for boot,first,g in [(1,0,command(0,1)),(1,1,command(5000,1,.3)),(0,1,command(5000,1,boot=0))]:
            loop=Loop(self.lib,boot)
            if first: loop.step(frame(0))
            self.blocked(loop.step(frame(first),g),'goal')

    def test_expiry_and_manual_restart(self):
        self.armed()
        for i in range(3,22):
            self.assertTrue(self.loop.step(frame(i)).valid)
        self.blocked(self.loop.step(frame(22),command(110000,3,.3)),'lease')
        self.blocked(self.loop.step(frame(23),command(115000,4,.3)),'goal')
        self.assertFalse(self.loop.step(frame(24)).valid)
        self.blocked(self.loop.step(frame(25),command(125000,1)),'goal')
        self.assertFalse(self.loop.step(frame(26)).valid)
        d=self.loop.step(frame(27),command(135000,1,session=2))
        self.assertEqual(d.mode,READY)
        self.assertTrue(self.loop.step(frame(28),command(140000,2,.1,session=2)).valid)

    def test_invalid_packets_never_extend_lease(self):
        for key,value in [('sequence',2),('sequence',1),('session',0),('boot',9),('model',1),
                          ('echo_us',15001),('yaw',float('nan')),('height',.0041),
                          ('forward',float('inf')),('yaw',-.81),('forward',-.56),('mode',9)]:
            with self.subTest(field=key,value=value):
                self.setUp()
                self.armed()
                g=command(15000,3,.2)
                setattr(g,key,value)
                self.blocked(self.loop.step(frame(3),g),'goal')
                self.assertEqual(self.loop.state.accepted,10000)

    def test_stale_echo_and_reset(self):
        self.armed()
        for i in range(3,8): self.loop.step(frame(i))
        self.blocked(self.loop.step(frame(8),command(4000,3)),'goal')
        self.loop=Loop(self.lib,2)
        self.loop.step(frame(0))
        self.blocked(self.loop.step(frame(1),command(5000,1)),'goal')

    def test_feedback_faults(self):
        for reason,change in [('imu',dict(imu_ok=0)),('imu',dict(imu_id=2)),
            ('imu',dict(imu_time=12999)),('imu',dict(imu_time=15001)),
            ('encoder',dict(encoder_time=9999)),('encoder',dict(encoders_ok=0)),
            ('encoder',dict(encoder_id=4)),('stop',dict(stop=1)),('drive_fault',dict(fault=1)),
            ('support',dict(supported=0)),('cycle',dict(now=20000))]:
            with self.subTest(change=change):
                self.setUp()
                self.armed()
                self.blocked(self.loop.step(frame(3,**change),command(15000,3,.1)),reason)
                self.assertFalse(self.loop.step(frame(4)).valid)

    def test_nonfinite_feedback(self):
        for field in ('up','gyro','q','dq','wheels'):
            self.setUp()
            self.armed()
            a=frame(3)
            getattr(a,field)[0]=float('nan')
            self.blocked(self.loop.step(a),'imu' if field in ('up','gyro') else 'encoder')

    def test_release(self):
        self.armed()
        self.blocked(self.loop.step(frame(3),command(15000,3,mode=RELEASE)),'release')

    def test_operator_requires_fresh_input(self):
        ns=10**12
        status=Status(1,345000,ns)
        for bad in (None,Stick(1,ns,True,.5,0,0),Stick(2,ns-41000000,True,0,0,0),
                    Stick(2,ns,True,0.,float('nan'),0),Stick(2,ns,True,1.1,0,0)):
            pilot=Operator(1,1)
            self.assertEqual(pilot.read(ns,status,Stick(1,ns,False,0,0,0)).mode,1)
            self.assertEqual(pilot.read(ns,status,bad).mode,RELEASE)
            self.assertIsNone(pilot.read(ns,status,Stick(3,ns,True,.5,0,0)))

    def test_no_invented_clock_or_hot_start(self):
        ns=10**12
        for unavailable in (None, Status(2,55,ns), Status(1,55,ns-35000001)):
            p=Operator(1,1)
            self.assertIsNone(p.read(ns,unavailable,Stick(0,ns,False,0,0,0)))
            self.assertTrue(p.closed)
        p=Operator(1,1)
        self.assertEqual(p.read(ns,Status(1,55,ns),Stick(1,ns,True,0,0,0)).mode,RELEASE)

    def test_wrap(self):
        # The local microsecond timer may wrap while the session remains valid.
        first=(2**32-13000)//5000
        for i in range(23):
            tick=first+i
            g=command(tick*5000,i,.1 if i==2 else 0) if i in (1,2) else None
            d=self.loop.step(frame(tick),g)
            if 2<=i<22: self.assertTrue(d.valid)
        self.blocked(d,'lease')

    def test_both_yaw_signs_and_scaling(self):
        for sign in (1,-1):
            self.setUp()
            d=self.armed(.52,sign*.7)
            raw=np.array([.52-sign*.7*.319,.52+sign*.7*.319]*2)
            np.testing.assert_allclose(d.wheel,.55*raw/max(abs(raw)),atol=1e-7)

    def test_attitude_and_saturation(self):
        with self.assertRaises(ValueError): self.loop.shadow((0,0,0),(0,0,0))
        with self.assertRaises(ValueError): self.loop.shadow((0,1),(0,0,0))
        a=math.radians(-2)
        u=self.loop.shadow((0,math.sin(a),math.cos(a)),(0,0,0))
        self.assertTrue(min(u[:2])>0>max(u[2:]))
        self.assertLessEqual(max(abs(np.degrees(self.loop.shadow((0,0,1),(9,9,0))))),4.00001)

    def test_lqr_numpy_parity(self):
        rng=np.random.default_rng(17)
        self.armed()
        K=design(DT)[-1]
        for i in range(3,1003):
            a=frame(i)
            tx,ty=rng.uniform(-.1,.1,2)
            a.up[:]=(tx,ty,math.sqrt(1-tx*tx-ty*ty))
            a.gyro[:]=rng.uniform(-.2,.2,3)
            a.q[:]=rng.uniform(2.5,2.7,4)
            a.dq[:]=rng.uniform(-.3,.3,4)
            d=self.loop.step(a,command(i*5000,i,mode=HOLD) if i%8==0 else None)
            self.assertTrue(d.valid)
            target=RIDE+np.clip(-K@np.array(d.x),-math.radians(4),math.radians(4))
            np.testing.assert_allclose(d.hip,target,atol=4e-7,rtol=0)

    def test_four_tilt_signs_without_encoder_feedback(self):
        for pitch,roll in ((1,0),(-1,0),(0,1),(0,-1)):
            a=math.radians(2)
            up=(roll*math.sin(a),pitch*math.sin(a),math.cos(a))
            fl,fr,rl,rr=self.loop.shadow(up,(0,0,0))
            # Positive pitch is nose down. Positive roll is left up.
            if pitch:
                self.assertLess((fl+fr-rl-rr)*pitch,0)
            else:
                self.assertGreater((fl+rl-fr-rr)*roll,0)
            loop=Loop(self.lib)
            s=frame(0,encoders_ok=0)
            s.up[:]=up
            self.blocked(loop.step(s),'encoder')

    def test_fixture_replay(self):
        f=fixture(self.lib)
        if f['status']=='not supplied':
            self.skipTest('Optional private IMU extract absent')
        self.assertEqual((f['cycles'],f['full_requests']),(30800,0))
        self.assertLess(f['max_flat_deg'],.01)
        self.assertEqual(sum(r['opposing'] for r in f['rows']),4)

    def test_mujoco(self):
        for case in ('pulse','drive','reverse','height'):
            row=exercise(self.lib,case)
            self.assertIsNone(row['fault'])
            if case=='drive': self.assertGreater(row['forward_m'],1.)
            if case=='reverse': self.assertLess(row['forward_m'],-.4)
            if case=='height': self.assertAlmostEqual(row['height_change_mm'],4.,delta=.3)
            if case=='pulse': self.assertLess(row['peak_tilt_deg'],3.5)
            if case!='height': self.assertLess(row['max_lqr_difference_rad'],5e-7)

    def test_dropped_inputs(self):
        for case,reason in [('link_loss','lease'),('imu_loss','imu'),('encoder_loss','encoder'),
                            ('release','release'),('stop','stop'),('stick_loss','release')]:
            row=exercise(self.lib,case)
            self.assertEqual(row['fault'],{'tick':208 if case in ('release','stick_loss') else 220,'reason':reason})
            self.assertEqual(row['requests_after_veto'],0)


if __name__=='__main__':
    unittest.main(verbosity=2)
