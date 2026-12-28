"""python exercise.py runs the motor-off HORIZON checks and saves SI logs.
The drive mixer and 4-contact support flag are simulation assumptions. Desk input
exercises the tilt term only. No transport, GPS or active motor interface.
"""
import csv
from hashlib import sha256
import json
import math
from collections import deque
from copy import copy
import sys
import numpy as np
import mujoco as mj
from bridge import (HERE, Loop, RIDE, REASONS, MODES, Sample, F, compile_host, sample)
from operator_input import Stick, Status, Operator

sys.path.insert(0,str(HERE/'sim'))
from plant import Case, Plant, DT, NEUTRAL
from controllers import design, estimate


def fixture(lib, folder=None):
    # Only replay a fixture when deliberately supplied. Fail closed on partial input.
    folder=HERE/'data' if folder is None else folder
    src=folder/'fixture.npz'
    if not src.exists() and not (folder/'provenance.json').exists():
        return dict(status='not supplied', cycles=0, rows=[])
    meta=json.loads((src.parent/'provenance.json').read_text())
    if sha256(src.read_bytes()).hexdigest()!=meta['extract_sha256']:
        raise ValueError('Fixture extract changed')
    with np.load(src,allow_pickle=False) as a:
        t=a['tick'].astype(int)
        q=a['q14'].astype(float)
        rates=a['g10'].astype(float)/1024
        age=np.rint(a['age']*meta['pin_scale_us']).astype(int)
        ok=(a['reason']==0)&(age>=0)&(age<=2000)
        if not np.all(np.diff(t)==1) or not np.all(ok):
            raise ValueError('Unexpected gap or read age in fixture window')
        counts=a['count'].astype(int)
    x,y,z,w=(q/np.linalg.norm(q,axis=1)[:,None]).T
    up=np.stack((2*(x*z-w*y),2*(w*x+y*z),1-2*(x*x+y*y)),axis=1)
    loop=Loop(lib)
    delta=np.empty((len(t),4))
    for i,(u,g) in enumerate(zip(up,rates)):
        delta[i]=np.degrees(loop.shadow(u,g))
        # Absence of encoders/support must veto a complete decision, even for good IMU input.
        s=Sample(now=int(t[i]*5000),imu_time=int(t[i]*5000-age[i]),imu_id=int(counts[i]),
                 imu_ok=1,up=(F*3)(*u),gyro=(F*3)(*g))
        if loop.step(s).valid:
            raise RuntimeError('IMU-only input reached complete output')
    fl,fr,rl,rr=delta.T
    roll=np.degrees(np.arctan2(-up[:,0],np.hypot(up[:,1],up[:,2])))
    pitch=np.degrees(np.arctan2(-up[:,1],up[:,2]))
    # Right-up and far-up are positive in the display convention. A positive
    # hip change shortens a leg. Opposing means the high side shortens.
    metrics=np.array([roll,pitch,(fr+rr-fl-rl)/4,(fl+fr-rl-rr)/4]).T
    def median(start):
        mask=(t>=start*200)&(t<(start+5)*200)
        if mask.sum()!=1000:
            raise ValueError('Incomplete fixture window')
        return np.median(metrics[mask],axis=0)
    previous=median(24)
    rows=[]
    for i,label in enumerate(('right','left','far','near')):
        start=40+32*i
        change=median(start)-previous
        k=i//2
        sign=1 if i%2==0 else -1
        rows.append(dict(lift=label,from_s=start,to_s=start+5,tilt_change_deg=float(change[k]),
                         hip_contrast_deg=float(change[k+2]),
                         opposing=bool(sign*change[k]>.5 and sign*change[k+2]>0)))
        previous=median(start+16)
    return dict(status='offline replay',cycles=len(t),full_requests=0,rows=rows,
                max_flat_deg=float(abs(delta[t<6000]).max()),
                limited=int((np.max(abs(delta),axis=1)>3.9999).sum()))


class LoadProbe(Plant):
    """Compare point sampling with a diagnostic mean over the last completed interval.

    Re-evaluate on a copy at each physics substep after setting drive torques.
    No extra forward() calls on the integrated state, no samples from the future.
    """
    def __init__(self,*args,**kwargs):
        self.window=deque()
        super().__init__(*args,**kwargs)
        self.window=deque(maxlen=self.substeps)

    def _forces(self):
        super()._forces()
        if self.window.maxlen is None:
            return
        probe=copy(self)
        probe.d=copy(self.d)
        mj.mj_forward(probe.m,probe.d)
        self.window.append(probe.contacts())

    def mean_support(self):
        if len(self.window)!=self.substeps:
            return False
        mean=np.mean([w[0] for w in self.window],axis=0)
        return bool(min(mean)>1 and not any(w[1] for w in self.window))


def exercise(lib,case, *, lag_ms=0, log=None, step=.001, window=False, loop=None,
             status_adapter=None, observe=None, substep=None, allow_inhibited=False):
    """Scripted 25 Hz operator and 200 Hz local loop. Optional log-only loop and status transport for offline tests."""
    turn_sign = -1 if case == 'turn_right' else 1
    profile = 'turn' if case == 'turn_right' else case
    scenarios={'drive':Case(5.),'reverse':Case(3.),'turn':Case(3.),'height':Case(3.),
               'pulse':Case(3.,moment=(85.,55.)), 'link_loss':Case(3.),
               'imu_loss':Case(3.,loss=(220,222)), 'release':Case(3.),
               'encoder_loss':Case(3.),'stop':Case(3.),'strip':Case(5.,.42,'strip'),
               'stick_loss':Case(3.)}
    c=scenarios[profile]
    sim=(LoadProbe if window else Plant)(c,calibration={'actuator_lag_ms':lag_ms},physics_dt=step)
    if loop is None:
        loop=Loop(lib)
    active=[]
    pilot=Operator(1,1)
    trail=[]
    first_fault=None
    ref=design(DT)[-1]
    max_err=0.
    for i in range(round(c.seconds/DT)):
        obs=sim.obs
        forces,extra=sim.contacts()
        supported=sim.mean_support() if window else bool(min(forces)>1. and not extra)
        a=sample(i,up=obs.up,gyro=obs.gyro,q=obs.q,dq=obs.dq,wheels=obs.wheel,
                 supported=supported,valid=obs.valid,stamp=round(obs.stamp*1e6),
                 stop=(case=='stop' and i==220))
        if case=='encoder_loss' and i==220:
            a.encoders_ok=0
        goal=None
        if i>=40 and i%8==0 and not (case=='link_loss' and i>=208) and first_fault is None:
            held=i>40 and not (case=='release' and i>=208)
            moving=held and i<round((c.seconds-.7)/DT)
            v={'drive':.32,'reverse':-.25,'turn':.24,'pulse':0.,'height':0.,'strip':.42}.get(profile,.25)
            # Separate host clock epoch to make cross-clock subtraction detectable.
            host=10**12+i*5_000_000
            status=Status(1,(i-1)*5000,host-4_000_000)
            if status_adapter is not None:
                status=status_adapter(status)
            stick=Stick(i,host,held,v/.55 if moving else 0.,
                        .50*turn_sign if profile=='turn' and moving else 0.,
                        1. if case=='height' and moving else 0.)
            goal=pilot.read(host,status,None if case=='stick_loss' and i>=208 else stick)
        d=loop.step(a,goal)
        if i>=48 and not d.valid and first_fault is None:
            first_fault=dict(tick=i,reason=REASONS[d.reason])
        if first_fault and d.valid:
            raise RuntimeError('Unexpected automatic recovery')
        req=NEUTRAL.copy()
        if d.valid:
            req=np.array([*d.hip,*d.wheel])
            active.append(i)
            if case!='height':
                expected=RIDE+np.clip(-ref@estimate(obs),-math.radians(4),math.radians(4))
                max_err=max(max_err,max(abs(req[:4]-expected)))
        # Only the virtual plant uses a neutral return on veto. The C output is invalid.
        m=sim.d.xmat[sim.base].reshape(3,3)
        heading=math.atan2(-m[1,1],-m[0,1])
        tilt=math.acos(np.clip(m[2,2],-1,1))
        trail.append([i,obs.t,MODES[d.mode],REASONS[d.reason],d.valid,int(d.accepted),
                      *sim.d.qpos[:3],heading,tilt,min(forces),*d.hip,*d.wheel,*obs.wheel,
                      int(supported),loop.state.forward,loop.state.yaw,loop.state.height])
        if observe is not None:
            observe(sim, d)
        sim.step(req, admit_substep=substep)
    if log:
        with log.open('w',newline='') as f:
            out=csv.writer(f)
            out.writerow(['tick','time_s','mode','reason','request_valid','goal_accepted','x_m','y_m',
                          'z_m','yaw_rad','tilt_rad','min_tire_normal_N']+
                          [f'{name}_{j}' for name in ('req_hip_rad','req_wheel_m_s','obs_wheel_m_s')
                           for j in ('FL','FR','RL','RR')]+
                          ['support_ok','active_forward_m_s','active_yaw_rad_s','active_height_m'])
            out.writerows(trail)
    if not active and not (allow_inhibited and first_fault):
        raise RuntimeError('No active ticks')
    b=np.array([row[6:12] for row in trail])
    start_fault=first_fault['tick'] if first_fault else None
    requested_after_fault=sum(any(row[12:20]) for row in trail[start_fault:]) if first_fault else None
    return dict(case=case,lag_ms=lag_ms,physics_ms=step*1000,
                support='interval_mean' if window else 'instant',
                low_load_samples=int((b[48:,5]<=1).sum()),cycles=len(b),active=len(active),
                requested_yaw_deg=float(math.degrees(sum(row[-2] for row in trail)*DT)),
                peak_tilt_deg=float(np.degrees(b[:,4].max())),
                forward_m=float(b[-1,0]-b[0,0]),turn_deg=float(np.degrees(b[-1,3]-b[0,3])),
                height_change_mm=float((np.median(b[350:420,2])-b[0,2])*1000),
                stopped_speed_m_s=float(np.max(np.abs(sim.obs.wheel))),
                max_lqr_difference_rad=float(max_err) if case!='height' else None,
                fault=first_fault,requests_after_veto=requested_after_fault)


def main():
    out=HERE/'results'
    out.mkdir(exist_ok=True)
    lib=compile_host()
    rows=[]
    for name in ('pulse','drive','reverse','turn','height','strip','link_loss','imu_loss',
                 'encoder_loss','release','stop','stick_loss'):
        r=exercise(lib,name,log=out/(name+'.csv'))
        rows.append(r)
        print(name, 'active',r['active'],'veto',r['fault'],'dx %.3f m, yaw %.2f deg, height %.2f mm, tilt %.2f deg'%
              (r['forward_m'],r['turn_deg'],r['height_change_mm'],r['peak_tilt_deg']),flush=True)
    rows.append(exercise(lib,'drive',lag_ms=10,log=out/'drive_lag.csv'))
    for name in ('turn','strip'):
        for step,window in [(.0005,False),(.001,True),(.0005,True)]:
            tag=f'{name}_{int(step*1e6)}us_'+('mean' if window else 'instant')
            r=exercise(lib,name,step=step,window=window,log=out/(tag+'.csv'))
            print(tag,r['low_load_samples'],r['fault'],r['requested_yaw_deg'],r['turn_deg'],flush=True)
            rows.append(r)
    capture=fixture(lib)
    print(capture)
    result=dict(mujoco=mj.__version__,numpy=np.__version__,sim=rows,fixture=capture)
    (out/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    main()
