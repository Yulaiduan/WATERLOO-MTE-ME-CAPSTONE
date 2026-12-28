"""python steering.py plots the 0.5 ms turn case. Requires matplotlib.
Uses the recorded body heading and simulated wheel velocities in m/s.
Integrated yaw-rate demand is a reference trajectory only.
"""
import csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

folder=Path(__file__).resolve().parent/'results'
with (folder/'turn_500us_instant.csv').open() as stream:
    raw=list(csv.DictReader(stream))


def col(key):
    return np.array([float(r[key]) for r in raw])


def difference(name):
    return sum(sign*col(f'{name}_wheel_m_s_{side}') for sign,side in
               ((1,'FR'),(1,'RR'),(-1,'FL'),(-1,'RL')))/2


t=col('time_s')
window=(t>=1)&(t<2)
target=difference('req')
seen=difference('obs')
yaw=np.degrees(col('yaw_rad'))
wish=np.degrees(np.cumsum(col('active_yaw_rad_s'))*.005)
if np.any(col('request_valid')[48:]!=1):
    raise RuntimeError('Turn was interrupted. Review the trial before plotting.')
ink,blue,orange='#152a42','#1461ac','#bb480e'
fig,ax=plt.subplots(2,1,figsize=(10.2,7.1),sharex=True)
fig.subplots_adjust(left=.115,right=.821,bottom=.16,top=.77,hspace=.46)
fig.text(.056,.943,'HORIZON     /     BASE CONTROL                                      MUJOCO V4     •     SIMULATED',size=10,color=blue,weight='bold')
fig.text(.056,.873,'The wheel speeds barely separate during the turn',color=ink,size=18,weight='bold')
fig.text(.056,.825,'Forward command 0.24 m/s     •     Left turn 0.40 rad/s for 2.08 s     •     No support interruption during the turn',size=10.3,color=ink)
for a,title,request,response,limits in zip(ax,
        ['Right minus left wheel speed (m/s)','Heading change (degrees)'],
        [target,wish],[seen,yaw],[(-.04,.30),(-5,54)]):
    a.set_title(title,loc='left',size=12,pad=7,color=ink,weight='bold')
    a.spines[['top','left','right','bottom']].set_visible(False)
    a.set_ylim(*limits)
    a.set_xlim(0,3)
    a.tick_params(length=0,labelsize=9,colors=ink,pad=6)
    a.grid(axis='y',color='#dce3eb',linewidth=.8)
    a.axvspan(1,2,facecolor='#eef4f9',zorder=-3)
    a.plot(t,request,ls='--',c=blue,lw=2.1,drawstyle='steps-post')
    a.plot(t,response,c=orange,lw=2.1)
for a,r,s,unit,method in [(ax[0],target[window].mean(),seen[window].mean(),'m/s','1–2 s mean'),
                           (ax[1],wish[-1],yaw[-1],'°','Final')]:
    a.text(1.03,.96,method,transform=a.transAxes,color=ink,size=10,weight='bold',va='top')
    for val,y,color,name in [(r,.72,blue,'Requested'),(s,.29,orange,'Simulated')]:
        a.text(1.03,y,name,transform=a.transAxes,color=color,size=9,va='top')
        label=f'{val:.3f} {unit}' if unit=='m/s' else f'{val:.2f}°'
        a.text(1.03,y-.118,label,transform=a.transAxes,color=color,size=13,weight='bold',va='top')
ax[1].set_xlabel('Time (s)',color=ink,labelpad=6)
fig.text(.056,.038,'0.5 ms physics step  /  5 ms control cycle  /  Shading marks the comparison window. Hardware response is unmeasured.',color='#405269',size=9.5)
fig.savefig(folder/'HORIZON_Steering.png',dpi=155,facecolor='white')
print('Mean gap and heading',target[window].mean(),seen[window].mean(),wish[-1],yaw[-1])
