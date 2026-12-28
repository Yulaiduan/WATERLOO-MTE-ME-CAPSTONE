"""MuJoCo sandbox for HORIZON. Import Plant from run.py or a custom policy.
reset() and step([4 hip radians, 4 wheel m/s]) return simulated sensor packets.
World +X forward, +Y left. Body +X left, +Y rearward. Experimental only.
"""
from collections import deque
from dataclasses import dataclass
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE/'model'
REF = json.loads((MODEL/'fixture.json').read_text())
NAMES = ('FL','FR','RL','RR')
RIDE = math.radians(150)
LIMITS = np.radians([121.,175.])
RADIUS, LINK = .15, .2963
DT = .005
V_MAX = REF['max_speed_m_s']
NEUTRAL = np.r_[np.full(4,RIDE),np.zeros(4)]


@dataclass(frozen=True)
class Case:
    seconds: float
    speed: float = 0.
    road: str = 'flat'
    moment: tuple = (0.,0.)  # pitch and roll, N m
    loss: tuple = (0,0)      # missing delivery window, integer ticks [start,end)
    friction: float | None = None


CASES = {
    'stand': Case(2.),
    'pulse': Case(3.,moment=(85.,55.)),
    'dropout': Case(3.,moment=(85.,55.),loss=(111,113)),
    'strip': Case(5.,.42,'strip'),
    'ledge': Case(10.,.42,'ledge'),
    'slick': Case(10.,.42,'ledge',friction=.35),
}


PROFILES = {
    'nominal': {},
    'delay': {'sensor_delay_ticks':2},
    'motor': {'actuator_lag_ms':10.},
    'spring': {'spring_scale':.90},
}


def settings(path=None, **changes):
    p = json.loads((HERE/'calibration.json').read_text())
    if path:
        changes = {**json.loads(Path(path).read_text()), **changes}
    if set(changes)-set(p):
        raise ValueError(f'Unknown settings: {set(changes)-set(p)}')
    p.update(changes)
    for key,value in p.items():
        if key == 'status':
            continue
        if key == 'spring_curve_deg_Nm':
            if value is not None:
                a = np.array(value,dtype=float)
                if (a.ndim!=2 or a.shape[1]!=5 or len(a)<2 or not np.isfinite(a).all()
                    or not np.all(np.diff(a[:,0])>0) or a[0,0]>120 or a[-1,0]<180):
                    raise ValueError('Supply ascending [deg,FL,FR,RL,RR] rows covering 120–180 degrees.')
        elif key in ('imu_site_m','gyro_bias_rad_s'):
            if np.shape(value)!=(3,) or not np.isfinite(value).all():
                raise ValueError(key)
        elif key.endswith('_ticks'):
            if type(value) is not int or not 0<=value<=200:
                raise ValueError(key)
        elif type(value) not in (int,float) or not math.isfinite(value) or value<0:
            raise ValueError(key)
    if p['friction']<=0 or p['contact_time_s']<.002:
        raise ValueError('Use positive friction and at least 2 ms contact time.')
    return p


@dataclass(frozen=True)
class Sensors:
    t: float                 # controller time, seconds
    stamp: float             # sample time, seconds
    valid: bool
    up: np.ndarray           # world up in body axes, ideal AHRS proxy
    gyro: np.ndarray         # body rad/s
    accel: np.ndarray        # site specific force m/s^2
    q: np.ndarray            # output hip rad
    dq: np.ndarray           # output hip rad/s
    wheel: np.ndarray        # wheel tangential speed m/s relative to chassis

    def tilt(self):
        x,y,z = self.up
        return np.array([math.atan2(y,z), math.atan2(x,math.hypot(y,z))])


def fixture_tree(case, p, step):
    """Return an independent XML tree so a diagnostic can replace its inertials."""
    tree = ET.parse(MODEL/'fixture.xml')
    tree.find('option').set('timestep',str(step))
    defaults = tree.find('default/geom')
    defaults.set('friction',f"{p['friction']} .002 .0001")
    defaults.set('solref',f"{p['contact_time_s']} 1")
    world = tree.find('worldbody')
    ledge = world.find("geom[@name='upper']")
    if case.road=='flat':
        world.remove(ledge)
    elif case.road=='strip':
        ledge.set('pos','.12 .35 .015')
        ledge.set('size','.12 .25 .015')
    elif case.road!='ledge':
        raise ValueError(case.road)
    for suffix,field in [('hip','hip'),('spin','spin')]:
        for name in NAMES:
            j = world.find(f".//joint[@name='{name}_{suffix}']")
            j.set('damping',str(p[field+'_damping_Nm_s_rad']))
            j.set('frictionloss',str(p[field+'_friction_loss_Nm']))
    body = world.find("body[@name='chassis']")
    ET.SubElement(body,'site',name='imu',pos=' '.join(map(str,p['imu_site_m'])),size='.006')
    sensor = ET.SubElement(tree.getroot(),'sensor')
    for kind in ('gyro','accelerometer'):
        ET.SubElement(sensor,kind,site='imu',name=kind)
    return tree


def make_model(case, p, step):
    tree = fixture_tree(case, p, step)
    return mj.MjModel.from_xml_string(ET.tostring(tree.getroot(),encoding='unicode'))


class Plant:
    def _build(self):
        return make_model(self.case, self.p, self.dt), REF['qpos']

    def __init__(self,case='pulse',calibration=None,seed=7,physics_dt=.001):
        self.case = CASES[case] if isinstance(case,str) else case
        self.seed = seed
        self.p = p = settings(**(calibration or {}))
        if self.case.friction is not None:
            p['friction'] = self.case.friction
        self.dt = physics_dt
        if physics_dt not in (.001,.0005):
            raise ValueError('Use 1 or 0.5 ms integration.')
        self.substeps = round(DT/self.dt)
        self.m, self.initial_pose = self._build()
        m = self.m
        self.d = mj.MjData(m)
        self.base = m.body('chassis').id
        self.tires = [m.geom(n+'_tire').id for n in NAMES]
        self.wheels = [m.body(n+'_wheel').id for n in NAMES]
        self.hq = np.array([m.joint(n+'_hip').qposadr[0] for n in NAMES])
        self.h,self.k,self.w = [np.array([m.joint(n+'_'+s).dofadr[0] for n in NAMES])
                               for s in ('hip','knee','spin')]
        self.stall = np.repeat([REF['hip_stall_Nm']*p['hip_torque_scale'],
                                REF['wheel_stall_Nm']*p['drive_torque_scale']],4)
        self.free = np.repeat([REF['hip_free_rad_s'],REF['wheel_free_rad_s']],4)
        self.slew = np.repeat([REF['hip_slew_rad_s'],REF['speed_slew_m_s2']],4)*self.dt
        self.spring = np.array(REF['support_Nm'])*p['spring_scale']
        self.curve = np.array(p['spring_curve_deg_Nm']) if p['spring_curve_deg_Nm'] is not None else None
        self.lag = 1.-math.exp(-self.dt*1000/p['actuator_lag_ms']) if p['actuator_lag_ms'] else 1.
        self.reset()

    def reset(self,seed=None):
        if seed is not None:
            self.seed = seed
        self.rng = np.random.default_rng(self.seed)
        mj.mj_resetData(self.m,self.d)
        self.d.qpos[:] = self.initial_pose
        self.tick = self.lost = self.gated = self.sat = self.bound_hits = 0
        self.target = NEUTRAL.copy()
        self.applied = np.zeros(8)
        self.peak = np.zeros(8)
        self.abs_work = self.max_coupling = self.overspeed = 0.
        self.commands = deque([NEUTRAL.copy() for _ in range(self.p['command_delay_ticks'])])
        self.samples = deque([None]*self.p['sensor_delay_ticks'])
        self.last = (np.array([0.,0.,1.]),np.zeros(3),np.zeros(3),NEUTRAL[:4].copy(),
                     np.zeros(4),np.zeros(4))
        self.stamp = -1.
        self.fresh = 1
        self._forces()
        mj.mj_forward(self.m,self.d)
        return self._sense()

    def spin(self):
        vel = self.d.qvel
        return vel[self.w]+(vel[self.h]+vel[self.k])

    def _sense(self):
        d,p = self.d,self.p
        t = self.tick*DT
        up = d.xmat[self.base,6:9].copy()
        gyro = d.sensordata[:3] + p['gyro_bias_rad_s']
        if p['tilt_noise_deg']:
            up += self.rng.normal(0,math.radians(p['tilt_noise_deg']),3)
            up /= np.linalg.norm(up)
        if p['gyro_noise_rad_s']:
            gyro += self.rng.normal(0,p['gyro_noise_rad_s'],3)
        packet = (up,gyro,d.sensordata[3:].copy(),d.qpos[self.hq],d.qvel[self.h],self.spin()*RADIUS)
        self.samples.append((t,packet))
        read = self.samples.popleft()
        a,b = self.case.loss
        if a<=self.tick<b or read is None:
            self.fresh = 0
        else:
            self.stamp,self.last = read
            self.fresh += 1
        self.obs = Sensors(t,self.stamp,self.fresh>=2,*(v.copy() for v in self.last))
        return self.obs

    def support(self,q):
        if self.curve is None:
            return self.spring*np.cos(q)
        return self.p['spring_scale']*np.array([np.interp(math.degrees(q[i]),self.curve[:,0],
                                                         self.curve[:,i+1]) for i in range(4)])

    def _forces(self):
        d,p = self.d,self.p
        q,dq = d.qpos[self.hq],d.qvel[self.h]
        omega = self.spin()
        rate = np.concatenate((dq,omega))
        fraction = abs(rate)/self.free
        limit = self.stall*np.maximum(0.,1.-fraction)
        request = np.concatenate((p['hip_kp_Nm_rad']*(self.target[:4]-q) - p['hip_kd_Nm_s_rad']*dq,
                                  p['drive_kv_Nm_s_rad']*(self.target[4:]/RADIUS-omega)))
        self.sat += int(np.any(abs(request)>limit+1e-10))
        self.overspeed = max(self.overspeed,float(fraction.max()))
        if isinstance(self.lag,np.ndarray) or self.lag<1.:
            request = self.applied+self.lag*(request-self.applied)
        self.applied = np.clip(request,-limit,limit)
        self.peak = np.maximum(self.peak,abs(self.applied))
        self.abs_work += self.dt*np.sum(abs(self.applied*rate))
        drive = self.applied[4:]
        d.qfrc_applied[self.h] = self.applied[:4] + self.support(q) + drive
        d.qfrc_applied[self.k] = drive
        d.qfrc_applied[self.w] = drive

    def step(self,command, *, admit_substep=None):
        """An optional offline gate can withhold the bounded target at each substep."""
        cmd = np.asarray(command,dtype=float)
        if cmd.shape!=(8,) or not np.isfinite(cmd).all():
            raise ValueError('Expected four hip angles in rad, then four wheel speeds in m/s.')
        bounded = np.concatenate((np.clip(cmd[:4],*LIMITS),np.clip(cmd[4:],-V_MAX,V_MAX)))
        self.bound_hits += int(np.any(cmd!=bounded))
        self.commands.append(bounded)
        desired = self.commands.popleft()
        if not self.obs.valid:
            self.gated += 1
            self.lost += int(self.fresh==0)
            desired = NEUTRAL
            self.commands = deque([NEUTRAL.copy() for _ in self.commands])
        # Chassis goes forward along world +X. Pitch axis is world +Y at rest.
        pulse = 100<=self.tick<130
        pitch,roll = self.case.moment
        self.d.xfrc_applied[self.base,3:6] = (roll,pitch,0.) if pulse else 0.
        for index in range(self.substeps):
            allowed = admit_substep is None or admit_substep(self, index)
            reference = desired if allowed else NEUTRAL
            self.target += np.clip(reference-self.target,-self.slew,self.slew)
            self._forces()
            mj.mj_step(self.m,self.d)
            err = self.d.qpos[self.hq+1]+2*self.d.qpos[self.hq]-math.pi
            self.max_coupling = max(self.max_coupling,float(abs(err).max()))
        self.tick += 1
        mj.mj_forward(self.m,self.d)
        if (self.d.warning.number.any() or abs(self.d.time-self.tick*DT)>1e-8
            or not np.isfinite(self.d.qpos).all() or not np.isfinite(self.d.qvel).all()):
            raise RuntimeError(f'Invalid integration at tick {self.tick}: {self.d.warning.number}')
        return self._sense()

    def contacts(self):
        loads = np.zeros(4)
        other = False
        f = np.empty(6)
        for i,contact in enumerate(self.d.contact):
            mj.mj_contactForce(self.m,self.d,i,f)
            if f[0]<=0:
                continue
            for idx in contact.geom:
                if idx in self.tires:
                    loads[self.tires.index(idx)] += f[0]
                    break
            else:
                other = True
        return loads,other
