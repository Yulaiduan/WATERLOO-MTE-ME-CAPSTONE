"""python cad/check_cad.py checks trusted URDF ZIPs in SI units. Outputs a local joint audit. No hardware validation. No hardware I/O."""
import argparse
import re
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np


def load_export(path, fixed=False, visuals=False, raw=False):
    """Keep leg joints. Lock chassis hardware in the exported zero pose for inspection."""
    with ZipFile(path) as z:
        name, = [n for n in z.namelist() if n.lower().endswith('.urdf')]
        u = ET.fromstring(z.read(name))
        links = u.findall('link')
        joints = u.findall('joint')
        info = dict(archive=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    source_links=len(links), source_joints=len(joints),
                    source_visuals=len(u.findall('link/visual')),
                    source_mass_sum_kg=sum(float(e.get('value')) for e in u.findall('link/inertial/mass')),
                    visuals_included=visuals, locked_for_inspection=fixed,
                    mimic_count=len(u.findall('joint/mimic')))
        info['parts'] = {Path(m.get('filename')).stem:l.get('name') for l in links
                         for m in l.findall('visual/geometry/mesh')
                         if Path(m.get('filename')).stem in ('Femur_Backplate','Tibia_Backplate','Wheel_Shaft','Leg_Shaft')}
        info['parents'] = {j.get('name'):[j.find('parent').get('link'), j.find('child').get('link')] for j in joints}
        if fixed:
            for j in joints:
                j.set('type','fixed')
                for item in list(j):
                    if item.tag not in ('parent','child','origin'):
                        j.remove(item)
        assets = {}
        for l in links:
            for c in l.findall('collision'):
                l.remove(c)
            for v in l.findall('visual'):
                if not visuals:
                    l.remove(v)
                    continue
                mesh = v.find('geometry/mesh')
                original = mesh.get('filename').removeprefix('package://')
                key = Path(original).name
                if key not in assets:
                    # Each CAD face is an OBJ object. MuJoCo only reads the first object.
                    # OBJ indices are global, so joining the face groups preserves connectivity.
                    assets[key] = re.sub(rb'(?m)^(?:o|g|usemtl|mtllib) [^\n]*\n',b'',z.read(original))
                mesh.set('filename',key)
        if raw:
            return u, assets, info
        opts = ET.SubElement(u,'mujoco')
        ET.SubElement(opts,'compiler',discardvisual='false',fusestatic='false',inertiafromgeom='false')
        spec = mj.MjSpec.from_string(ET.tostring(u,encoding='unicode'),assets=assets)
        # Thin CAD surfaces are for display alone. Dynamics use the explicit URDF inertias.
        for mesh in spec.meshes:
            mesh.inertia = mj.mjtMeshInertia.mjMESH_INERTIA_SHELL
        model = spec.compile()
        if visuals:
            info['mesh_triangles'] = int(model.nmeshface)
            assert model.nmeshface == sum(b.count(b'\nf ') for b in assets.values())
        info['compiled_geoms'] = model.ngeom
        info['compiled_joints'] = model.njnt
        if visuals and model.ngeom != info['source_visuals']:
            raise ValueError('Visual count changed')
        return model, info


def probe(m, hip, knee, wheel, v4=False, guided=False):
    d = mj.MjData(m)
    out = []
    for angle in (150,155):
        q = np.deg2rad(angle)
        d.joint(hip).qpos[0] = np.pi-q if guided else q
        if guided:
            d.joint(knee).qpos[0] = 2*(np.pi-q)
        if v4:
            d.joint(knee).qpos[0] = np.pi - 2*q
        mj.mj_forward(m,d)
        assert np.isfinite(d.xanchor).all()
        out.append(d.xanchor[[m.joint(j).id for j in (hip,knee,wheel)]].copy())
    delta = (out[1]-out[0])*1000
    return dict(hip_degrees=[30,25] if guided else [150,155], knee_travel_mm=float(np.linalg.norm(delta[1])),
                axle_travel_mm=float(np.linalg.norm(delta[2])), axle_z_change_mm=float(delta[2,2]))


def build_rig(pinned, chassis, visuals):
    """Provisional front right mounting. The ideal guide must be supplied explicitly."""
    u,assets,info = load_export(pinned,False,visuals,True)
    c,ca,ci = load_export(chassis,True,visuals,True)
    if (info['parts']['Tibia_Backplate'] != info['parents']['revolute_4'][1] or
        info['parents']['revolute_5'][0] != info['parts']['Tibia_Backplate']):
        raise ValueError('This leg lacks the expected lower link. Cannot mount it as V114.')
    # Prefix names to avoid merging assets from different Onshape documents.
    for el in c.findall('link')+c.findall('joint'):
        el.set('name','base_'+el.get('name'))
        for ref in el.findall('parent')+el.findall('child'):
            ref.set('link','base_'+ref.get('link'))
        for mesh in el.iter('mesh'):
            mesh.set('filename','base_'+mesh.get('filename'))
        u.append(el)
    assets.update({'base_'+k:v for k,v in ca.items()})
    u.set('name','HORIZON inspection V114, assumed guide')
    mount = ET.SubElement(u,'joint',type='fixed',name='inspection_mount')
    ET.SubElement(mount,'parent',link='base_root')
    ET.SubElement(mount,'child',link='root')
    # Outer panel x = -157.5 mm. Plate annulus face x = +36.144 mm in leg coordinates.
    ET.SubElement(mount,'origin',xyz='-0.193644 -0.34925 0',rpy='0 0 0')
    opts = ET.SubElement(u,'mujoco')
    ET.SubElement(opts,'compiler',discardvisual='false',fusestatic='false',inertiafromgeom='false')
    spec = mj.MjSpec.from_string(ET.tostring(u,encoding='unicode'),assets=assets)
    for mesh in spec.meshes:
        mesh.inertia = mj.mjtMeshInertia.mjMESH_INERTIA_SHELL
    spec.add_equality(name='assumed_guide',type=mj.mjtEq.mjEQ_JOINT,
                      objtype=mj.mjtObj.mjOBJ_JOINT,name1='revolute_4',name2='revolute_2',
                      data=[0,2,0,0,0,0,0,0,0,0,0])
    spec.option.gravity[:] = 0
    m = spec.compile()
    if visuals:
        info['combined_mesh_triangles'] = int(m.nmeshface)
        assert m.nmeshface == sum(b.count(b'\nf ') for b in assets.values())
        assert m.ngeom == ci['source_visuals'] + info['source_visuals']
    info['combined_geoms'] = m.ngeom
    info['assumption'] = 'Right front mount at [-193.644,-349.25,0] mm. Prescribed q4=2*q2 and q2=pi-q_V4. No belt drive or contact dynamics.'
    info['probe'] = probe(m,'revolute_2','revolute_4','revolute_5',guided=True)
    data = mj.MjData(m)
    j2,j4,j5 = [m.joint('revolute_'+i).id for i in ('2','4','5')]
    errors,jerrors = [],[]
    for angle in range(121,176):
        q = np.deg2rad(180-angle)
        data.joint('revolute_2').qpos[0] = q
        data.joint('revolute_4').qpos[0] = 2*q
        mj.mj_forward(m,data)
        assert data.nefc == 1 and abs(data.efc_pos[0])<1e-9
        delta = data.xanchor[j5] - data.xanchor[j2]
        errors.append(float(np.linalg.norm(delta[1:] - [0,-.5926*np.sin(q)])*1000))
        jac = np.zeros((3,m.nv))
        mj.mj_jac(m,data,jac,None,data.xanchor[j5],m.jnt_bodyid[j5])
        dz = -jac[2,m.jnt_dofadr[j2]] - 2*jac[2,m.jnt_dofadr[j4]]
        jerrors.append(float(abs(dz-.5926*np.cos(q))*1000))
    info.update(positions=len(errors),max_path_error_mm=max(errors),max_jacobian_error_mm_per_rad=max(jerrors))
    if max(errors+jerrors)>.01:
        raise ValueError('Recheck V114 mapping and dimensions')
    return m,info


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    defaults = Path.home()/'Downloads'
    ap.add_argument('--leg',type=Path,default=defaults/'HORIZON-LegMain-Rigid.zip')
    ap.add_argument('--chassis',type=Path,default=defaults/'HORIZON-ChassisCoarse-Rigid.zip')
    ap.add_argument('--pinned',type=Path,default=defaults/'HORIZON-LegV114-Rigid.zip')
    ap.add_argument('--baseline',type=Path,default=Path(__file__).resolve().parent.parent/'sim/model/fixture.xml')
    ap.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'audit')
    ap.add_argument('--visuals',action='store_true',help='Load all OBJ visuals and save local inspection models.')
    args = ap.parse_args()
    args.output.mkdir(exist_ok=True,parents=True)
    report = {'mujoco':mj.__version__, 'scope':'Independent component inspection only. Hidden instances included. No collisions, controller or hardware calibration.'}
    for key,path in [('leg',args.leg),('chassis',args.chassis)]:
        model, item = load_export(path,key=='chassis',args.visuals)
        data = mj.MjData(model)
        mj.mj_forward(model,data)
        assert np.isfinite(data.xpos).all()
        if key=='leg':
            model_leg = model
            for joint,part in [('revolute_2','Femur_Backplate'),('revolute_5','Wheel_Shaft')]:
                if item['parents'][joint][1]!=item['parts'][part]:
                    raise ValueError('Joint mapping changed. Inspect '+joint+' before reusing this test.')
            item['probe'] = probe(model,'revolute_2','revolute_4','revolute_5')
            item['hip_drives_axle_in_raw_tree'] = item['probe']['axle_travel_mm']>1e-4
        if args.visuals:
            save = args.output/(key+'.mjb')
            mj.mj_saveModel(model,str(save),None)
            check = mj.MjModel.from_binary_path(str(save))
            assert check.ngeom == model.ngeom and check.njnt == model.njnt
        report[key] = item
        print(key,item['compiled_geoms'],item['compiled_joints'],item.get('probe',''),flush=True)
    if args.pinned.is_file():
        rig, details = build_rig(args.pinned,args.chassis,args.visuals)
        report['v114_chassis'] = details
        report['leg']['same_guided_probe'] = probe(model_leg,'revolute_2','revolute_4','revolute_5',guided=True)
        if args.visuals:
            save = args.output/'one_leg.mjb'
            mj.mj_saveModel(rig,str(save),None)
            saved = mj.MjModel.from_binary_path(str(save))
            assert saved.neq == 1 and saved.ngeom == rig.ngeom
            assert details['probe'] == probe(saved,'revolute_2','revolute_4','revolute_5',guided=True)
        print('V114',details['probe'],details['max_path_error_mm'])
    if args.baseline.is_file():
        ref = mj.MjModel.from_xml_path(str(args.baseline))
        report['v4_ideal_guide'] = probe(ref,'FL_hip','FL_knee','FL_spin',True)
        print(report['v4_ideal_guide'])
    (args.output/'checks.json').write_text(json.dumps(report,indent=2)+'\n')
