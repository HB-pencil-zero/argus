import bpy, json, os, math
import numpy as np
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
sc=bpy.context.scene
shards=sorted([o for o in sc.objects if o.name.startswith('Porcelain shard')],key=lambda o:o.name)
audit={'objects':len(sc.objects),'collections':[c.name for c in bpy.data.collections],'images':[{'name':i.name,'size':list(i.size),'packed':bool(i.packed_file),'filepath':i.filepath} for i in bpy.data.images],'hero_objects':[{'name':o.name,'dimensions':list(o.dimensions),'origin':list(o.location)} for o in sc.objects if o.name.startswith(('Walnut museum','Intact vase','Polished limestone','Camera'))], 'fragment_count':len(shards), 'fragment_dimension_range_m':[min(max(o.dimensions) for o in shards),max(max(o.dimensions) for o in shards)]}
json.dump(audit,open(ROOT+'/out/'+('repaired_asset_audit.json' if sc.get('bond_calibration') else 'asset_audit.json'),'w'),indent=2)
for o in list(sc.objects):
 if o.rigid_body and o.rigid_body.type=='PASSIVE':
  o.hide_render=True
  bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_remove()
rw=sc.rigidbody_world;rw.point_cache.frame_start=1;rw.point_cache.frame_end=90
mass=np.array([o.rigid_body.mass for o in shards]);mass/=mass.sum()
pos=[]
for f in range(1,76):
 sc.frame_set(f);bpy.context.view_layer.update()
 pos.append(np.array([tuple(o.matrix_world.translation) for o in shards]))
p=np.array(pos);dt=rw.time_scale/sc.render.fps
vel=np.diff(p,axis=0)/dt;com=np.einsum('tni,n->ti',p,mass)
release=int(sc.get('impact_frame',59))-(6 if sc.get('bond_calibration') else 1)
v0=vel[release-2];g=np.array([0.,0.,-9.81]);result=[]
for f in range(release+1,release+13):
 elapsed=(f-release)*dt;expected=vel[release-2]+g*elapsed
 actual=vel[f-2]
 expected_energy=float((mass*np.sum(expected**2,axis=1)).sum()/2)
 energy=float((mass*np.sum(actual**2,axis=1)).sum()/2)
 result.append({'raw_frame':f,'centroid_velocity':((com[f-1]-com[f-2])/dt).tolist(),'energy_per_unit_mass':energy,'gravity_accounted_expected_energy':expected_energy,'relative_energy_excess':(energy-expected_energy)/max(expected_energy,1e-8),'rigid_pair_distance_rms_m':float(np.sqrt(((np.linalg.norm(p[f-1]-com[f-1],axis=1)-np.linalg.norm(p[release-1]-com[release-1],axis=1))**2).mean()))})
json.dump({'case':'contact-free release with identical keyframed input poses and no passive colliders','dt_s':dt,'release':release,'samples':result},open(ROOT+'/out/'+('repaired_control.json' if sc.get('bond_calibration') else 'baseline_control.json'),'w'),indent=2)
print('AUDIT',audit,flush=True);print('CONTROL',result,flush=True)

if sc.get('bond_calibration'):
 pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
 for device in pref.devices:device.use=device.type=='OPTIX'
 sc.render.use_motion_blur=False;sc.cycles.samples=64
 folder=ROOT+'/out/preview/control';os.makedirs(folder,exist_ok=True)
 for frame in [release,release+1,release+4]:
  sc.frame_set(frame);sc.render.filepath=folder+'/%04d.png'%frame
  bpy.ops.render.render(write_still=True)
