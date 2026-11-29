"""Regenerate collision constrained Mantaflow from a durable manifest and authored set."""
import os,sys,json,hashlib,time,subprocess
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
SPEC=json.loads((O/'collision_config.json').read_text())
CONFIG_HASH=hashlib.sha256(json.dumps(SPEC,sort_keys=True).encode()).hexdigest()[:16]
CACHE=Path(os.environ['TMPDIR'])/'campfire_cache'/CONFIG_HASH
assert str(CACHE.resolve()).startswith('@ARGUS_TMP@/argus_v62_campfire_push_r1_m1/'),str(CACHE)
CACHE.mkdir(parents=True,exist_ok=True)
(CACHE/'configuration.json').write_text(json.dumps(SPEC,indent=2))

def rig(clear=True):
 import bpy
 from mathutils import Matrix
 if clear:
  bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 s=bpy.context.scene;s.render.fps=24;s.frame_start=1;s.frame_end=300
 coll=bpy.data.collections.new('Collision constrained source rig');s.collection.children.link(coll)
 def mesh(name,vs,fs,matrix=None):
  me=bpy.data.meshes.new(name);me.from_pydata(vs,[],fs);me.update();o=bpy.data.objects.new(name,me);coll.objects.link(o)
  if matrix:o.matrix_world=Matrix(matrix)
  return o
 ds=SPEC['domain'];dims=ds['dims']
 vs=[(x*dims[0]/2,y*dims[1]/2,z*dims[2]/2) for x,y,z in [(-1,-1,-1),(-1,-1,1),(-1,1,-1),(-1,1,1),(1,-1,-1),(1,-1,1),(1,1,-1),(1,1,1)]]
 fs=[(0,4,6,2),(1,3,7,5),(0,1,5,4),(2,6,7,3),(0,2,3,1),(4,5,7,6)]
 domain=mesh('Verified Mantaflow collision domain',vs,fs,ds['matrix'])
 mod=domain.modifiers.new('Mantaflow combustion','FLUID');mod.fluid_type='DOMAIN';d=mod.domain_settings;d.domain_type='GAS'
 keys=['resolution_max','use_noise','use_adaptive_domain','adapt_margin','adapt_threshold','vorticity','flame_vorticity','burning_rate','flame_smoke','flame_ignition','flame_max_temp','alpha','beta','time_scale','use_dissolve_smoke','dissolve_speed','use_dissolve_smoke_log','timesteps_min','timesteps_max','cfl_condition','cache_type','cache_data_format','cache_noise_format','cache_frame_start','cache_frame_end','cache_resumable','delete_in_obstacle']
 for k in keys:
  if k in ds['settings']:setattr(d,k,ds['settings'][k])
 d.cache_directory=str(CACHE/'raw');d.cache_frame_offset=0
 for ent in SPEC['sources']:
  o=mesh(ent['object'],ent['vertices'],ent['faces'],ent['matrix']);m=o.modifiers.new('Verified fuel pocket','FLUID');m.fluid_type='FLOW';f=m.flow_settings
  for k in ['flow_type','flow_behavior','surface_distance','volume_density','density','temperature','use_initial_velocity','velocity_coord','velocity_normal','velocity_factor','use_plane_init','subframes']:
   if k in ent['settings']:setattr(f,k,ent['settings'][k])
  for fr,val in enumerate(ent['fuel_animation'],1):f.fuel_amount=val;f.keyframe_insert('fuel_amount',frame=fr)
  o.hide_render=True;o.display_type='WIRE'
 proxies=bpy.data.collections.new('Watertight hearth collision proxies');s.collection.children.link(proxies)
 for ent in SPEC['colliders']:
  o=mesh(ent['name'],ent['vertices'],ent['faces']);coll.objects.unlink(o);proxies.objects.link(o)
  m=o.modifiers.new('FireCollision','FLUID');m.fluid_type='EFFECTOR';e=m.effector_settings;e.effector_type='COLLISION';e.use_effector=True;e.use_plane_init=False;e.surface_distance=ent['surface_distance'];e.subframes=0
  o.hide_render=True;o.hide_viewport=False;o.display_type='WIRE';o['render_source']=ent['source'];o['watertight']=True
 d.effector_group=proxies
 for ent in SPEC['forces']:
  bpy.ops.object.effector_add(type='TURBULENCE',location=ent['location']);o=bpy.context.object;o.name=ent['name']
  for k in ['strength','size','noise','seed']:setattr(o.field,k,ent[k])
 bpy.ops.object.select_all(action='DESELECT');domain.select_set(True);bpy.context.view_layer.objects.active=domain
 s['configuration_hash']=CONFIG_HASH;s['cache_root']=str(CACHE);s.frame_set(1)
 return domain

def bake(end=300,resume=False):
 import bpy
 if resume:
  bpy.ops.wm.open_mainfile(filepath=str(CACHE/'source_rig.blend'),load_ui=False);domain=bpy.data.objects['Verified Mantaflow collision domain']
 else:domain=rig()
 s=bpy.context.scene;d=domain.modifiers[0].domain_settings;d.cache_frame_end=end;s.frame_end=end
 bpy.context.view_layer.objects.active=domain;domain.select_set(True)
 bpy.ops.wm.save_as_mainfile(filepath=str(CACHE/'source_rig.blend'))
 t=time.monotonic();print('COLLISION_BAKE_START',CONFIG_HASH,end,flush=True)
 if not resume and end>60 and 'timestep_schedule' in SPEC:
  d.cache_frame_end=60;s.frame_end=60;d.timesteps_max=SPEC['timestep_schedule']['warmup_1_60'];bpy.ops.fluid.bake_data()
  d.cache_frame_end=end;s.frame_end=end;d.timesteps_max=SPEC['timestep_schedule']['delivery_61_300'];s.frame_set(60)
 bpy.ops.fluid.bake_data()
 if d.use_noise:bpy.ops.fluid.bake_noise()
 bpy.ops.wm.save_as_mainfile(filepath=str(CACHE/'source_rig.blend'))
 report={'hash':CONFIG_HASH,'end':end,'seconds':time.monotonic()-t,'cache':str(CACHE),'colliders':len(SPEC['colliders']),'voxel_m':SPEC['voxel_m']}
 (O/f'collision_bake_{end}.json').write_text(json.dumps(report,indent=2));print('COLLISION_BAKE_FINISHED',report,flush=True)

def convert(end=240):
 import openvdb as v,bpy
 from mathutils import Vector
 bpy.ops.wm.open_mainfile(filepath=str(CACHE/'source_rig.blend'),load_ui=False)
 scene=bpy.context.scene;domain=bpy.data.objects['Verified Mantaflow collision domain']
 dest=CACHE/'playback';dest.mkdir(exist_ok=True);report=[]
 for i in range(1,end+1):
  src=CACHE/f'raw/data/fluid_data_{i+60:04d}.vdb';target=dest/f'fire_{i:04d}.vdb'
  grids=[v.read(str(src),key) for key in ['flame','density']]
  scene.frame_set(i+60);ev=domain.evaluated_get(bpy.context.evaluated_depsgraph_get());bounds=[ev.matrix_world@Vector(c) for c in ev.bound_box]
  h=SPEC['voxel_m'];origin=[min(c[k] for c in bounds)+h*.5 for k in range(3)]
  gridres=grids[0].metadata['file_base_resolution']
  for k in range(3):assert abs((max(c[k] for c in bounds)-min(c[k] for c in bounds))/h-gridres[k])<.05,(i,k,bounds,gridres)
  for g in grids:g.transform=v.createLinearTransform(matrix=[[h,0,0,0],[0,h,0,0],[0,0,h,0],[*origin,1]])
  v.write(str(target),grids)
  report.append({'output':i,'simulation':i+60,'path':str(target),'grids':[g.name for g in grids],'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'active_flame_voxels':grids[0].activeVoxelCount(),'adaptive_world_origin_cell_center':origin,'base_resolution':list(gridres)})
 (O/'collision_dependencies.json').write_text(json.dumps(report,indent=2));print('VALIDATED',len(report),'mapped dependencies',flush=True)

def assemble():
 import bpy
 sys.path.insert(0,str(R));import make_scene as M
 bpy.ops.wm.open_mainfile(filepath=str(O/'forest_set.blend'),load_ui=False);s=bpy.context.scene
 with bpy.data.libraries.load(str(CACHE/'source_rig.blend'),link=False) as (src,dst):dst.collections=src.collections
 for coll in dst.collections:
  if coll and coll.name not in s.collection.children:s.collection.children.link(coll)
 domain=bpy.data.objects['Verified Mantaflow collision domain'];domain.hide_render=True;domain.hide_viewport=True
 v=bpy.data.volumes.new('Verified collision bake, explicit delivery mapping');v.filepath=str(CACHE/'playback/fire_0001.vdb');v.is_sequence=True;v.frame_start=61;v.frame_duration=240;v.frame_offset=0;v.sequence_mode='CLIP'
 ob=bpy.data.objects.new('Mantaflow VDB playback',v);s.collection.objects.link(ob);v.materials.append(bpy.data.materials['F3 density and flame independent transfer']);v.render.step_size=.03;v.render.clipping=.0001
 s.frame_start=61;s.frame_end=300;s.cycles.transparent_max_bounces=24;s.cycles.volume_bounces=2;s.cycles.samples=48;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX'
 s.cycles.volume_max_steps=512
 v.materials[0].cycles.volume_step_rate=1.0
 for obj in s.objects:
  if obj.type=='MESH' and 'mist' in obj.name.lower():
   for mat in obj.data.materials:
    if mat:mat.cycles.volume_step_rate=8.0
 s['render_refinement']='48 max samples; OPTIX denoise; fine .03 m fire steps; smooth low-frequency mist uses step multiplier8; max512 steps'
 s['configuration_hash']=CONFIG_HASH;s['cache_root']=str(CACHE)
 s.cycles.denoiser='OPENIMAGEDENOISE';s.cycles.denoising_use_gpu=False;s.cycles.texture_limit='512';s.render.use_simplify=True;s.cycles.adaptive_threshold=.5;s.cycles.adaptive_min_samples=4;s.cycles.volume_bounces=1;s.cycles.volume_step_rate=4;s.cycles.volume_max_steps=256;s.cycles.time_limit=4.0
 s['output_mapping']='delivery i 1..240 -> simulation i+60 61..300 -> playback fire_i.vdb; scene frame i+60'
 s['collision_provenance']='collision_config.json;19 watertight proxies;MODULAR OPENVDB;delete_in_obstacle'
 M.gpu();s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene_candidate.blend'))

if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
 stage=args[0]
 if stage=='bake':bake(int(args[1]) if len(args)>1 else 300,'resume' in args)
 elif stage=='convert':convert(int(args[1]) if len(args)>1 else 240)
 elif stage=='assemble':assemble()
