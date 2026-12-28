"""python run.py [--case pulse --controller all --out runs].
Integrate HORIZON for one or more cases. Save SI CSV, JSON and a portable
interactive replay. Simulated contact, attitude and torque are uncalibrated.
"""
import argparse
import csv
import hashlib
from dataclasses import asdict
from datetime import datetime
import json
import math
from pathlib import Path
import sys

import mujoco as mj
import numpy as np

from plant import Plant, PROFILES, CASES, NAMES, DT, HERE, REF, settings
from controllers import make


def wheel_rear(sim):
    d,m = sim.d,sim.m
    ext = np.linalg.norm(d.geom_xmat[sim.tires,:3]*m.geom_size[sim.tires],axis=1)
    return float(np.min(d.geom_xpos[sim.tires,0]-ext))


def channels(prefix,unit,values):
    return {f'{prefix}_{n}_{unit}':v for n,v in zip(NAMES,values,strict=True)}


def episode(case_name,controller,cal=None,seed=7,dt=.001,case=None,record=None,policy=None,lag_group="all"):
    sim = Plant(case if case is not None else case_name,cal,seed,dt)
    if lag_group in ("hip","drive"):
        sim.lag = np.repeat([sim.lag,1.] if lag_group=="hip" else [1.,sim.lag],4)
    elif lag_group!="all":
        raise ValueError(lag_group)
    c,d = sim.case,sim.d
    ctrl = make(controller,c.speed) if policy is None else policy
    n = round(c.seconds/DT)
    start = float(d.qpos[0])
    frames,history,angles = [],[],[]
    clear, streak = None,0
    nonwheel = 0
    peak_angle = -1
    minimum = math.inf
    maximum = -math.inf
    for i in range(n+1):
        obs = sim.obs
        x,y,z = d.xmat[sim.base,6:9]
        pitch,roll = math.atan2(y,z),math.atan2(x,math.hypot(y,z))
        tilt = math.degrees(math.acos(np.clip(z,-1.,1.)))
        angles.append(tilt)
        loads,extra = sim.contacts()
        nonwheel += int(extra)
        back = wheel_rear(sim)
        q = d.qpos[sim.hq]
        minimum,maximum = min(minimum,q.min()),max(maximum,q.max())
        if c.road=='ledge':
            # All tire envelopes past the edge with all four wheels loaded for 0.10 s.
            streak = streak+1 if back>0 and min(loads)>1 and not extra else 0
            if clear is None and streak>=21:
                clear = round((i-20)*DT,4)
        if i%4==0:
            frames.append([*d.qpos,np.degrees(pitch),np.degrees(roll),tilt,*sim.applied[:4],
                           *loads,int(obs.valid),*sim.target[:4]])
        if tilt>peak_angle:
            peak_angle,peak_t = tilt,obs.t
        if i==n:
            break
        cmd = np.array(ctrl(obs),dtype=float)
        if record:
            row = dict(t_s=obs.t,stamp_s=obs.stamp,valid=int(obs.valid),
                       x_m=d.qpos[0],y_m=d.qpos[1],z_m=d.qpos[2],vx_m_s=d.qvel[0],
                       pitch_deg=math.degrees(pitch),roll_deg=math.degrees(roll),tilt_deg=tilt,
                       rear_envelope_x_m=back,other_contact=int(extra))
            for p,u,v in [('hip','rad',q),('hip_rate','rad_s',d.qvel[sim.h]),('wheel','rad_s',sim.spin()),
                          ('request_hip','rad',cmd[:4]),('request_wheel','m_s',cmd[4:]),
                          ('target_hip','rad',sim.target[:4]),('target_wheel','m_s',sim.target[4:]),
                          ('hip_motor','Nm',sim.applied[:4]),('wheel_motor','Nm',sim.applied[4:]),
                          ('spring','Nm',sim.support(q)),('normal','N',loads)]:
                row.update(channels(p,u,v))
            for p,v in [('imu_up',obs.up),('gyro_rad_s',obs.gyro),('accel_m_s2',obs.accel)]:
                row.update({f'{p}_{ax}':a for ax,a in zip('xyz',v)})
            for p,u,v in [('sense_hip','rad',obs.q),('sense_rate','rad_s',obs.dq),('sense_wheel','m_s',obs.wheel)]:
                row.update(channels(p,u,v))
            history.append(row)
        sim.step(cmd)
    if record:
        with Path(record).open('w',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(history[0]))
            writer.writeheader()
            writer.writerows(history)
    settling = None
    if any(c.moment):
        above = np.flatnonzero(np.array(angles)[130:]>.5)
        index = int(above[-1]+1) if len(above) else 0
        if index+130<=n-40:
            settling = round(index*DT,4)
    stats = dict(case=case_name,controller=controller,seed=seed,physics_dt_s=dt,
                 total_s=c.seconds,mu=sim.p['friction'],peak_tilt_deg=peak_angle,peak_t_s=peak_t,
                 final_tilt_deg=angles[-1],rms_tilt_deg=float(np.sqrt(np.mean(np.square(angles)))),
                 peak_hip_Nm=float(sim.peak[:4].max()),peak_drive_Nm=float(sim.peak[4:].max()),
                 abs_work_J=float(sim.abs_work),saturation_pct=100*sim.sat/(n*sim.substeps),
                 max_speed_fraction=sim.overspeed,command_clipped_ticks=sim.bound_hits,
                 hip_min_deg=float(np.degrees(minimum)),hip_max_deg=float(np.degrees(maximum)),
                 max_coupling_error_rad=sim.max_coupling,nonwheel_samples=nonwheel,
                 travel_m=float(d.qpos[0]-start),final_x_m=float(d.qpos[0]),
                 settle_s=settling,clear_s=clear,gated_ticks=sim.gated,missing_ticks=sim.lost,
                 mpc_constrained_ticks=getattr(ctrl,'active',None),
                 mpc_max_projected_step_rad=getattr(ctrl,'residual',None))
    return dict(stats=stats,scenario=asdict(c),frames=np.round(frames,6).tolist())


def selection(name):
    return ['fixed','lqr','mpc'] if name=='all' else [name]


def render(data):
    root = HERE/'web'
    source = (root/'replay.html').read_text()
    return source.replace('/*LIBRARY*/',(root/'three.min.js').read_text()).replace(
        '/*VIEWER*/',(root/'view.js').read_text()).replace('/*RECORDS*/',
        json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c'))


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('--case',choices=['all',*CASES],default='all')
    a.add_argument('--controller',choices=['all','fixed','lqr','mpc'],default='all')
    a.add_argument('--config',type=Path)
    a.add_argument('--out',type=Path,default=HERE/'runs'/datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    a.add_argument('--seed',type=int,default=7)
    a.add_argument('--dt',type=float,choices=(.001,.0005),default=.001)
    a.add_argument('--sweep',action='store_true',help="Also test 10 ms sensor delay, 10 ms actuator lag and 90% support separately.")
    a.add_argument('--no-html',action='store_true')
    a.add_argument('--no-traces',action='store_true')
    args = a.parse_args()
    p = settings(args.config)
    data = []
    cases = list(CASES) if args.case=='all' else [args.case]
    args.out.mkdir(parents=True,exist_ok=False)
    profiles = PROFILES if args.sweep else {'nominal':{}}
    for profile,overrides in profiles.items():
        trial = settings(**{**p,**overrides})
        directory = args.out if profile=='nominal' else args.out/profile
        directory.mkdir(exist_ok=True)
        for case in cases:
            for name in selection(args.controller):
                record = None if args.no_traces else directory/f'{case}-{name}.csv'
                r = episode(case,name,trial,args.seed,args.dt,record=record)
                r['stats']['profile'] = profile
                data.append(r)
                s = r['stats']
                print(f"{profile:8} {case:8} {name:5} tilt {s['peak_tilt_deg']:6.2f} deg | hip {s['peak_hip_Nm']:5.1f} Nm | "
                      f"travel {s['travel_m']:5.2f} m | clearance {s['clear_s']}",flush=True)
    write_csv(args.out/'summary.csv',[r['stats'] for r in data])
    files = [*HERE.glob('*.py'),*(HERE/'model').iterdir(),*(HERE/'web').iterdir(),HERE/'calibration.json']
    meta = dict(snapshot=REF['revision'],mass_kg=REF['mass_kg'],parameters=p,profile_overrides=profiles,
                python=sys.version.split()[0],mujoco=mj.__version__,numpy=np.__version__,
                cases={c:asdict(CASES[c]) for c in cases},
                sha256={str(f.relative_to(HERE)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
                results=[r['stats'] for r in data])
    (args.out/'run.json').write_text(json.dumps(meta,indent=2,allow_nan=False)+'\n')
    if not args.no_html:
        html = args.out/'HORIZON_Replay.html'
        html.write_text(render(data))
        print(html)


if __name__=='__main__':
    main()
