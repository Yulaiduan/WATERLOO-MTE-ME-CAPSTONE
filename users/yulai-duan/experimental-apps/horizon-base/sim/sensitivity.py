"""python sensitivity.py — run the matched 100 mm ledge checks and write
checks/lag.csv. Vary motor time constant (ms), integration step (s) and
wheel servo gain (N m s/rad) in simulation only. No hardware conclusions.
"""
from plant import HERE
from run import episode, write_csv


def main():
    (HERE/'checks').mkdir(exist_ok=True)
    rows=[]
    for dt,lag,gain in [(.001,0,12),(.001,5,12),(.001,10,12),(.0005,10,12),
                        (.001,10,6),(.0005,10,6),(.001,10,3),(.001,0,6)]:
        for name in ('lqr','mpc'):
            r=episode('ledge',name,{'actuator_lag_ms':lag,'drive_kv_Nm_s_rad':gain},dt=dt)
            s=r['stats']
            rows.append(dict(actuator_lag_ms=lag,drive_kv_Nm_s_rad=gain,**s))
            print(dt,lag,gain,name,s['clear_s'],round(s['peak_tilt_deg'],2),round(s['travel_m'],2),
                  round(s['abs_work_J']),flush=True)
    write_csv(HERE/'checks'/'lag.csv',rows)
    isolate()


def isolate():
    rows=[]
    for group in ('hip','drive'):
        for name in ('lqr','mpc'):
            r=episode('ledge',name,{'actuator_lag_ms':10.},lag_group=group)
            rows.append(dict(lag_group=group,actuator_lag_ms=10.,**r['stats']))
            print(group,name,r['stats']['clear_s'],round(r['stats']['peak_tilt_deg'],3),flush=True)
    write_csv(HERE/'checks'/'isolated.csv',rows)


if __name__=='__main__':
    main()
