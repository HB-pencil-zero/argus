import bpy,os,sys,json,math,bmesh
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;cam=s.camera
r={'camera_frames':[],'fluid':[],'domains':[],'preserved':{}}
glass=bpy.data.objects['Bordeaux • hand-blown crystal • 239 mm'];dec=bpy.data.objects['Decanter • curved crystal / rolled pouring lip'];slate=bpy.data.objects['Dark slate serving stone']
foot=[glass.matrix_world@v.co for v in glass.data.vertices if v.co.z<.016]
rim=[glass.matrix_world@v.co for v in glass.data.vertices if v.co.z>.243]
domains=[ob for ob in s.objects if any(md.type=='FLUID' and md.fluid_type=='DOMAIN' for md in ob.modifiers)]
for ob in domains:
 md=next(md for md in ob.modifiers if md.type=='FLUID' and md.fluid_type=='DOMAIN');d=md.domain_settings;path=os.path.realpath(bpy.path.abspath(d.cache_directory))
 assert path.startswith(m.CACHE+'/'),path
 r['domains'].append({'name':ob.name,'path':path,'resolution':d.resolution_max,'mesh_scale':d.mesh_scale,'mesh_files':len(os.listdir(os.path.join(path,'mesh'))),'config_files':len(os.listdir(os.path.join(path,'config'))),'data_files':len(os.listdir(os.path.join(path,'data'))),'baked_mesh':d.has_cache_baked_mesh})
for f in range(1,241):
 s.frame_set(f);bpy.context.view_layer.update()
 pf=[world_to_camera_view(s,cam,p) for p in foot];pr=[world_to_camera_view(s,cam,p) for p in rim]
 lip=[world_to_camera_view(s,cam,dec.matrix_world@Vector((.0118*math.cos(a),.0118*math.sin(a),.202))) for a in [i*math.pi/8 for i in range(16)]]
 ps=[world_to_camera_view(s,cam,slate.matrix_world@Vector(v)) for v in slate.bound_box]
 fr={'frame':f,'foot_clearance_px':min(p.y for p in pf)*720,'glass_height_pct':(max(p.y for p in pr)-min(p.y for p in pf))*100,'foot_x':[min(p.x for p in pf),max(p.x for p in pf)],'foot_y':[min(p.y for p in pf),max(p.y for p in pf)],'bowl_x':sum(p.x for p in pr)/len(pr),'lip_xy':[[p.x,p.y] for p in lip],'slate_xy':[[p.x,p.y] for p in ps]}
 assert fr['foot_clearance_px']>35,(f,fr)
 assert .04<fr['foot_x'][0]<fr['foot_x'][1]<.96,(f,fr)
 assert .05<fr['foot_y'][0]<fr['foot_y'][1]<.95,(f,fr)
 assert 68<fr['glass_height_pct']<78,(f,fr)
 r['camera_frames'].append(fr)
 if f in [1,80,160,180,210,240]:
  dg=bpy.context.evaluated_depsgraph_get()
  for ob in domains:
   ev=ob.evaluated_get(dg);me=ev.to_mesh();pts=[ev.matrix_world@v.co for v in me.vertices];bm=bmesh.new();bm.from_mesh(me);vol=abs(bm.calc_volume(signed=True))*abs(ev.matrix_world.determinant());bm.free()
   rr={'frame':f,'name':ob.name,'vertices':len(me.vertices),'polygons':len(me.polygons),'volume_ml':vol*1e6,'min_xyz':[min(p[k] for p in pts) for k in range(3)] if pts else None,'max_xyz':[max(p[k] for p in pts) for k in range(3)] if pts else None};ev.to_mesh_clear()
   # Check normals modifier does not replace the solver topology.
   nodes=[md for md in ob.modifiers if md.type=='NODES']
   for md in nodes:md.show_viewport=False
   bpy.context.view_layer.update();ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();rr['vertices_before_nodes']=len(me.vertices);ev.to_mesh_clear()
   for md in nodes:md.show_viewport=True
   assert rr['vertices']==rr['vertices_before_nodes'],rr
   if ob.name.startswith('WINE'):assert rr['vertices']>10000,rr
   r['fluid'].append(rr)
r['summary']={'glass_height_pct':[min(v['glass_height_pct'] for v in r['camera_frames']),max(v['glass_height_pct'] for v in r['camera_frames'])],'minimum_foot_clearance_px':min(v['foot_clearance_px'] for v in r['camera_frames']),'bowl_center_x':[min(v['bowl_x'] for v in r['camera_frames']),max(v['bowl_x'] for v in r['camera_frames'])],'lens_mm':cam.data.lens,'fstop':cam.data.dof.aperture_fstop,'cycles_samples':s.cycles.samples,'bounces':{n:getattr(s.cycles,n) for n in ['max_bounces','transmission_bounces','glossy_bounces','transparent_max_bounces','volume_bounces']}}
json.dump(r,open('out/repair_scene_verification.json','w'),indent=2);print(json.dumps(r['summary'],indent=2));print(json.dumps(r['fluid'],indent=2))
