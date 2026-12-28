"""python cad/preview.py --angle 150 renders the local MJB to PNG. Degrees, forward kinematics only."""
import argparse
from pathlib import Path
import mujoco as mj
import numpy as np
from PIL import Image

here = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--angle',default=150,type=float,help='Phase 1 hip angle, 121 to 175 degrees')
ap.add_argument('--save',type=Path,default=here/'audit/pose.png')
ap.add_argument('--model',type=Path,default=here/'audit/one_leg.mjb')
args=ap.parse_args()
if not 121<=args.angle<=175:
    ap.error('Stay within 121 to 175 degrees.')
m=mj.MjModel.from_binary_path(str(args.model))
d=mj.MjData(m)
d.joint('revolute_2').qpos[0]=np.deg2rad(180-args.angle)
d.joint('revolute_4').qpos[0]=2*d.joint('revolute_2').qpos[0]
mj.mj_forward(m,d)
import ctypes as ct
import tempfile
import subprocess

# Use the compiled MuJoCo vertices, triangle indices and actual world poses.
def unit(x):
    return x/np.linalg.norm(x)
look=unit(np.array([-.88,-.48,.50]))
right=unit(np.cross([0,0,1],look))
basis=np.stack([right,np.cross(right,look),look],axis=1)
def surface(i):
    mi=m.geom_dataid[i]
    a=m.mesh_vertadr[mi]
    verts=m.mesh_vert[a:a+m.mesh_vertnum[mi]]
    points=(verts@d.geom_xmat[i].reshape(3,3).T+d.geom_xpos[i])@basis
    b=m.mesh_faceadr[mi]
    faces=m.mesh_face[b:b+m.mesh_facenum[mi]]
    return points,faces
geom=[surface(i) for i in range(m.ngeom)]
lo=np.min([a.min(0) for a,_ in geom],0)
hi=np.max([a.max(0) for a,_ in geom],0)
w,h=2800,1960
scale=min((w-192)/(hi[0]-lo[0]),(h-190)/(hi[1]-lo[1]))
z=np.full((h,w),-1e8,np.float32)
rgb=np.empty((h,w,3),np.float32)
rgb[:]=[245,248,250]
with tempfile.TemporaryDirectory() as tmp:
    lib=Path(tmp)/'draw.so'
    subprocess.run(['cc','-O3','-shared','-fPIC',str(here/'shade.c'),'-o',str(lib),'-lm'],check=True)
    draw=ct.CDLL(str(lib)).draw
    ptr=ct.c_void_p
    draw.argtypes=[ct.c_int,ct.c_int,ptr,ptr,ct.c_int,ptr,ptr,ptr]
    draw.restype=None
    for i,(a,f) in enumerate(geom):
        # Show one pair of overlapping access covers in the preview only.
        if m.mesh(m.geom_dataid[i]).name in {'base_Electronics_Access_Cover_2',
                                             'base_Electronics_Access_Cover_1',
                                             'base_Battery_Cover','base_Battery_Cover_1'}:
            continue
        xyz=np.ascontiguousarray((a-(lo+hi)/2)*scale+[w/2,h/2,0],np.float32)
        clr=np.ascontiguousarray(m.geom_rgba[i,:3]*218+20,np.float32)
        if m.geom_bodyid[i]>=m.body('root').id:
            clr=np.array([34,150,175],np.float32) if m.geom_bodyid[i] in (m.body('fixed_shaft_bearing_carrier_1').id,m.body('bearing___knee_outer').id) else np.array([46,72,96],np.float32)
        draw(w,h,rgb.ctypes.data,z.ctypes.data,len(f),xyz.ctypes.data,f.ctypes.data,clr.ctypes.data)
edges=np.zeros((h,w),bool)
for di in (-2,2):
    for k in (0,1):edges|=(z-np.roll(z,di,k))>9
rgb[edges]*=.64
img=Image.fromarray(np.uint8(np.clip(rgb,0,255))).resize((w//2,h//2),Image.Resampling.LANCZOS)
img.save(args.save)
