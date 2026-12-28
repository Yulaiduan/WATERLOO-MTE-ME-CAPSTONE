"""python verify.py runs deterministic headless checks in SI units. Add --write
to export ideal linkage curves to checks/. These checks do not certify the robot.
"""
import sys
import unittest
import math
import numpy as np
import mujoco as mj

from plant import DT, REF, HERE, NEUTRAL, NAMES, RADIUS, LINK, Plant, settings
from controllers import MPC, MPC_DT, MPC_BOUND, design, make
from run import write_csv, episode


def sweep():
    sim=Plant('stand')
    m,d=sim.m,sim.d
    F=np.array([0.,0.,190.]) # illustrative vertical axle force in N
    rows=[]
    for degrees in np.linspace(120,180,121):
        angle=math.radians(degrees)
        d.qpos[sim.hq]=angle
        d.qpos[sim.hq+1]=np.pi-2*angle
        mj.mj_forward(m,d)
        rise=-2*LINK*math.cos(angle)
        drop=2*LINK*math.sin(angle)
        inverse=math.pi-math.asin(drop/(2*LINK))
        epsilon=1e-6
        fd=(2*LINK*math.sin(angle-epsilon)-2*LINK*math.sin(angle+epsilon))/(2*epsilon)
        for i,name in enumerate(NAMES):
            hip=m.body(name+'_upper').id
            wheel=sim.wheels[i]
            delta=d.xmat[sim.base].reshape(3,3).T@(d.xpos[wheel]-d.xpos[hip])
            geom=[(.120918 if i%2==0 else -.120918),0.,-drop]
            jac=np.zeros((3,m.nv))
            mj.mj_jacBody(m,d,jac,None,wheel)
            effective=jac[:,sim.h[i]]-2*jac[:,sim.k[i]]
            rows.append(dict(corner=name,angle_deg=degrees,drop_m=drop,sim_drop_m=-delta[2],
                ideal_longitudinal_m=0.,sim_longitudinal_m=delta[1],height_m=drop+RADIUS,
                error_m=np.linalg.norm(delta-geom),inverse_error_rad=abs(inverse-angle),
                dz_dq_m_rad=rise,sim_dz_dq_m_rad=effective[2],fd_m_rad=fd,
                fd_error=abs(fd-rise),jac_error=np.linalg.norm(effective-[0.,0.,rise]),
                illustrated_load_Nm=float(F@effective)))
    return rows


class Tests(unittest.TestCase):
    def test_shape(self):
        s=Plant()
        self.assertEqual((s.m.nq,s.m.nv,s.m.neq),(19,18,4))
        self.assertAlmostEqual(s.m.body_mass.sum(),80.412612)
        self.assertAlmostEqual(s.d.qpos[2],.4463)
        for n in NAMES:
            self.assertLess(s.d.body(n+'_lower').xpos[0],s.d.body(n+'_upper').xpos[0])

    def test_kinematics(self):
        rows=sweep()
        for k,tol in [('error_m',1e-12),('jac_error',1e-12),('fd_error',1e-8),('inverse_error_rad',1e-12)]:
            self.assertLess(max(row[k] for row in rows),tol)

    def test_rest(self):
        s=Plant('stand')
        for _ in range(400):
            s.step(NEUTRAL)
        self.assertAlmostEqual(sum(s.contacts()[0]),REF['mass_kg']*9.81,delta=.2)
        self.assertTrue(np.allclose(s.obs.accel,[0.,0.,9.81],atol=.01))
        self.assertLess(abs(s.d.qpos[2]-.4463),.001)
        self.assertLess(s.max_coupling,1e-5)

    def test_imu_interruption(self):
        s=Plant('dropout')
        invalid=[]
        for i in range(160):
            if not s.obs.valid:
                invalid.append(i)
            s.step(NEUTRAL)
        self.assertEqual(invalid,[111,112,113])
        self.assertEqual((s.gated,s.lost),(3,2))

    def test_action(self):
        s=Plant()
        with self.assertRaises(ValueError): s.step(np.full(8,np.nan))
        s.step(np.full(8,200.))
        self.assertTrue(np.allclose(s.target-NEUTRAL,np.repeat([3.,2.],4)*DT))
        self.assertLessEqual(max(abs(s.applied)-s.stall),0)
        self.assertEqual(s.bound_hits,1)

    def test_config(self):
        with self.assertRaises(ValueError): settings(unknown=1)
        with self.assertRaises(ValueError): settings(friction=0.)
        with self.assertRaises(ValueError): settings(sensor_delay_ticks=-1)
        with self.assertRaises(ValueError): settings(spring_curve_deg_Nm=[[150,0,0,0,0]])
        curve=[[120,-10,-20,-30,-40],[180,-20,-30,-40,-50]]
        s=Plant(calibration={'spring_curve_deg_Nm':curve,'command_delay_ticks':1})
        self.assertTrue(np.allclose(s.support(NEUTRAL[:4]),[-15,-25,-35,-45]))
        s.step(NEUTRAL+.1)
        np.testing.assert_array_equal(s.target,NEUTRAL)

    def test_mpc(self):
        c=MPC(0.)
        x=np.arange(6)*1e-4
        np.testing.assert_allclose(c.correct(x),-design(MPC_DT)[-1]@x,atol=1e-9)
        self.assertLessEqual(max(abs(c.correct(x*1000))),MPC_BOUND)
        self.assertGreater(c.active,0)
        self.assertLess(c.residual,1e-8)

    def test_controllers(self):
        for c in ['fixed','lqr','mpc']:
            run=episode('pulse',c)
            self.assertLess(run['stats']['peak_tilt_deg'],{'fixed':8,'lqr':2.1,'mpc':3.4}[c])
            self.assertEqual(run['stats']['nonwheel_samples'],0)

    def test_repeat(self):
        s=Plant('strip',calibration={'gyro_noise_rad_s':.02},seed=42)
        def trial():
            s.reset()
            policy=make('lqr',s.case.speed)
            for _ in range(230):
                s.step(policy(s.obs))
            return s.d.qpos.copy()
        np.testing.assert_array_equal(trial(),trial())

if __name__=='__main__':
    if '--write' in sys.argv:
        sys.argv.remove('--write')
        (HERE/'checks').mkdir(exist_ok=True)
        (HERE/'checks').mkdir(exist_ok=True)
        write_csv(HERE/'checks'/'linkage.csv',sweep())
    unittest.main(verbosity=2)
