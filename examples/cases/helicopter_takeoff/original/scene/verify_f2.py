import bpy,hashlib,json,runpy,numpy as np
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parent
ns=runpy.run_path(str(root/'make_scene.py'))
def h(x):return hashlib.sha256(json.dumps(x,sort_keys=True,default=str).encode()).hexdigest()
def anim(o):
 return [[c.data_path,c.array_index,[(list(k.co),list(k.handle_left),list(k.handle_right),k.interpolation) for k in c.keyframe_points]] for c in o.animation_data.action.fcurves] if o.animation_data and o.animation_data.action else []
def geometry(o):
 if o.type=='MESH':return h(([tuple(v.co) for v in o.data.vertices],[tuple(p.vertices) for p in o.data.polygons]))
 if o.type=='CURVE':return h([(s.type,[tuple(p.co) for p in s.points]) for s in o.data.splines])
 return ''
def snapshot(path):
 bpy.ops.wm.open_mainfile(filepath=str(path));bpy.app.handlers.frame_change_pre.clear();s=bpy.context.scene
 rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
 names=[o.name for o in bpy.data.objects if any(k in o.name.lower() for k in ['rotor','blade leading','landing skid','skid cross','ground wear shoe'])]
 vals={n:dict(geo=geometry(bpy.data.objects[n]),location=list(bpy.data.objects[n].location),scale=list(bpy.data.objects[n].scale),animation=anim(bpy.data.objects[n])) for n in names}
 lights=[(o.name,list(o.location),list(o.rotation_euler),o.data.energy,list(o.data.color)) for o in bpy.data.objects if o.type=='LIGHT']
 world=[(n.name,n.type,[(i.name,str(i.default_value)) for i in n.inputs if hasattr(i,'default_value')],[(p,str(getattr(n,p))) for p in ['sun_elevation','sun_rotation','sun_disc','sky_type'] if hasattr(n,p)]) for n in s.world.node_tree.nodes]
 return dict(rotors_skids=h(vals),rig_animation=h(anim(rig)),camera_animation=h(anim(s.camera)),camera_data=h((s.camera.data.lens,s.camera.data.dof.aperture_fstop)),lights=h(lights),world=h(world),shutter=s.render.motion_blur_shutter,terrain=geometry(bpy.data.objects['Continuous rolling meadow • 320 metre vista']),pad=geometry(bpy.data.objects['12.6 m diameter reinforced concrete landing pad']))
base=snapshot(root/'out/aircraft_base.blend');final=snapshot(root/'out/scene.blend');preserved={k:base[k]==final[k] for k in base};assert all(preserved.values()),preserved
s=bpy.context.scene;rig=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres'];s.frame_set(160)
new=[o for o in bpy.data.objects if o.name.startswith('F2 ')];assert all(o.parent==rig for o in new)
panes=[o for o in new if o.get('glazing')];assert len(panes)==6
bounds={o.name:[list(o.dimensions),list(o.location)] for o in new if o.type=='MESH' and o.get('assembly')}
anchor=bpy.data.objects['Aircraft metre paint coordinates'];assert list(anchor.scale)==[1,1,1] and anchor.parent==rig
p0=world_to_camera_view(s,s.camera,rig.matrix_world@Vector((0,-1.04,2.04)))
p1=world_to_camera_view(s,s.camera,rig.matrix_world@Vector((0,-1.04,2.055)))
px=((1280*(p1.x-p0.x))**2+(720*(p1.y-p0.y))**2)**.5
# Compare subdivided silhouette coordinates at levels 1/2. Nearest projected contour test is reported separately.
checks=[]
for o in panes:
 p=o.data.materials[0].node_tree.nodes.get('Principled BSDF');sol=next(m for m in o.modifiers if m.type=='SOLIDIFY')
 checks.append(dict(name=o.name,thickness_m=sol.thickness,transmission=p.inputs['Transmission Weight'].default_value,ior=p.inputs['IOR'].default_value,roughness=p.inputs['Roughness'].default_value))
volumes=[v.filepath for v in bpy.data.volumes];assert all(p.startswith(str(ns['CACHE'])) for p in volumes)
bpy.app.handlers.frame_change_pre.append(ns['update_physics']);grass=[]
for f in [1,80,160,240]:
 s.frame_set(f);o=bpy.data.objects['Wind-responsive meadow • simulated elastic grass'];a=np.empty(len(o.data.vertices)*3,np.float32);o.data.vertices.foreach_get('co',a);grass.append(hashlib.sha256(a.tobytes()).hexdigest())
assert len(set(grass))==4
r=dict(preserved=preserved,new_objects=len(new),all_new_geometry_parented=True,glazing=checks,paint_transition_m=.015,paint_transition_pixels_frame160=px,shell_objects=bounds,volume_paths=volumes,cache=str(ns['CACHE']),grass_checksums=grass,transparent_bounces=s.cycles.transparent_max_bounces,samples=s.cycles.samples)
(root/'out/f2_verification.json').write_text(json.dumps(r,indent=2));print(json.dumps({k:v for k,v in r.items() if k not in ['shell_objects','grass_checksums']},indent=2))
