import bpy,runpy,json,hashlib,numpy as np
from pathlib import Path
root=Path(__file__).resolve().parent
ns=runpy.run_path(str(root/'make_scene.py'));cache=ns['CACHE']
def digest(ob):
 d={'location':list(ob.location),'rotation':list(ob.rotation_euler),'scale':list(ob.scale),'parent':ob.parent.name if ob.parent else None}
 if ob.type=='MESH':
  a=np.empty(len(ob.data.vertices)*3,np.float32);ob.data.vertices.foreach_get('co',a);d['mesh']=hashlib.sha256(a.tobytes()).hexdigest()
 if ob.animation_data and ob.animation_data.action:
  d['animation']=[(c.data_path,c.array_index,[(list(k.co),k.interpolation) for k in c.keyframe_points]) for c in ob.animation_data.action.fcurves]
 return d
names=['12.6 m diameter reinforced concrete landing pad','Helipad H crossbar','Helipad H upright','Precision lofted cabin • glazed shell','Tapered monocoque tail boom','RESCUE 07 • aircraft motion rig • metres','Cinema camera • low lateral dolly']
bpy.ops.wm.open_mainfile(filepath=str(root/'out/lighting_base.blend'));bpy.context.scene.frame_set(1)
base={name:digest(bpy.data.objects[name]) for name in names}
light=[(o.name,o.data.energy,list(o.data.color),list(o.rotation_euler)) for o in bpy.data.objects if o.type=='LIGHT']
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'));bpy.context.scene.frame_set(1)
current={name:digest(bpy.data.objects[name]) for name in names}
data=np.load(cache/'grass_static.npz');p=data['base'];errors=p[:,2]-ns['terrain_z'](p[:,0],p[:,1])
bend=np.load(cache/'grass_bend.npy',mmap_mode='r');debris=np.load(cache/'debris.npy',mmap_mode='r')
r={'preserved':{n:base[n]==current[n] for n in names},'lights_preserved':light==[(o.name,o.data.energy,list(o.data.color),list(o.rotation_euler)) for o in bpy.data.objects if o.type=='LIGHT'],'grass_roots':len(p),'root_height_offset_min_max_m':[float(errors.min()),float(errors.max())],'minimum_root_radius_m':float(np.linalg.norm(p[:,:2],axis=1).min()),'root_ids_unique':len(np.unique(data['root_ids']))==len(p),'bends':{str(f):hashlib.sha256(bend[f-1].tobytes()).hexdigest()[:16] for f in [1,80,160,220,240]},'terrain_range_m':{},'shared_branches':{},'cache':str(cache),'vdb_frames':len(list((cache/'dust').glob('*.vdb')))}
for bounds in [(-20,20,-20,20),(-200,200,20,400),(-1000,1000,400,1200)]:
 x,y=np.meshgrid(np.linspace(bounds[0],bounds[1],100),np.linspace(bounds[2],bounds[3],100));z=ns['terrain_z'](x,y);r['terrain_range_m'][str(bounds)]=[float(z.min()),float(z.max())]
for me in bpy.data.meshes:
 if me.name.startswith('Shared rotated branch'):r['shared_branches'][me.name]={'vertices':len(me.vertices),'instances':me.users}
r['spherical_crowns_remaining']=sum(o.name.startswith('Irregular distant oak') for o in bpy.data.objects)
r['cache_in_workspace']=[str(p) for p in root.rglob('*') if p.suffix in ('.vdb','.uni','.bphys','.npz','.npy')]
(root/'out/f1_verification.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
