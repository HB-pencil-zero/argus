"""Surgical F3: resolved Mantaflow fuel pockets, independent smoke transfer."""
import bpy,math,json,time,os
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';CACHE=Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2')/'cache_f3'

def bake(end=100,resume=False):
 bpy.ops.wm.open_mainfile(filepath=str(O/('simulation_f3.blend' if resume else 'simulation_refined.blend')),load_ui=False)
 s=bpy.context.scene;s.frame_set(1)
 domain=bpy.data.objects['Mantaflow Fire Smoke Domain'];d=domain.modifiers[0].domain_settings
 if not resume:
  domain.dimensions=(2.8,2.8,3.6);domain.location=(0,0,1.7)
  bpy.ops.object.select_all(action='DESELECT');domain.select_set(True);bpy.context.view_layer.objects.active=domain;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
  d.resolution_max=160;d.use_noise=False;d.use_adaptive_domain=True;d.adapt_margin=10;d.adapt_threshold=.003
  d.cache_type='MODULAR';d.cache_directory=str(CACHE);d.cache_data_format='OPENVDB';d.cache_frame_start=1;d.cache_frame_offset=0;d.cache_resumable=True
  d.burning_rate=1.1;d.beta=1.45;d.alpha=.15;d.vorticity=.45;d.flame_vorticity=.7
  d.time_scale=.9;d.timesteps_min=1;d.timesteps_max=6;d.use_dissolve_smoke=True;d.dissolve_speed=55;d.use_dissolve_smoke_log=True;d.flame_smoke=.65
  poses=[(-.36,-.03,.28),(.34,.08,.30),(-.02,-.29,.29),(-.03,.30,.37)]
  flows=sorted([o for o in s.objects if any(m.type=='FLUID' and m.fluid_type=='FLOW' for m in o.modifiers)],key=lambda o:o.name)
  for i,(o,pos) in enumerate(zip(flows,poses)):
   o.animation_data_clear();o.location=pos;o.dimensions=(.21,.19,.17)
   bpy.context.view_layer.objects.active=o;bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
   f=next(m.flow_settings for m in o.modifiers if m.type=='FLUID');f.flow_type='BOTH';f.flow_behavior='INFLOW';f.surface_distance=.6;f.volume_density=.8;f.density=.2;f.temperature=1.4;f.use_initial_velocity=True;f.velocity_coord=(.1,.025,.2)
   for fr in range(1,304,5):
    f.fuel_amount=.8+.11*math.sin(fr*.17+i*1.8)+.06*math.sin(fr*.43+i);f.keyframe_insert('fuel_amount',frame=fr)
  for o in s.objects:
   if o.type=='EMPTY' and o.field and o.field.type=='TURBULENCE':o.field.strength=.28;o.field.size=.38
 d.cache_frame_end=end;s.frame_end=end
 bpy.context.view_layer.objects.active=domain;bpy.ops.object.select_all(action='DESELECT');domain.select_set(True)
 s.frame_set(1 if not resume else 100)
 bpy.ops.wm.save_as_mainfile(filepath=str(O/'simulation_f3.blend'))
 t=time.monotonic();print('F3_BAKE_START',end,resume,flush=True);bpy.ops.fluid.bake_data();print('F3_BAKE_FINISH',time.monotonic()-t,flush=True)
 bpy.ops.wm.save_as_mainfile(filepath=str(O/'simulation_f3.blend'))
 (O/f'f3_bake_{end}.json').write_text(json.dumps({'seconds':time.monotonic()-t,'end':end,'voxel_m':3.6/160,'domain':[2.8,2.8,3.6],'resolution':160}))

def patch(iteration=0):
 bpy.ops.wm.open_mainfile(filepath=str(O/'f3_base.blend'),load_ui=False);s=bpy.context.scene
 for o in list(s.objects):
  if any(m.type=='FLUID' for m in o.modifiers):bpy.data.objects.remove(o,do_unlink=True)
 with bpy.data.libraries.load(str(O/'simulation_f3.blend'),link=False) as (src,dst):dst.objects=src.objects
 coll=bpy.data.collections.new('F3 inspectable Mantaflow source rig');s.collection.children.link(coll);coll.hide_render=True;coll.hide_viewport=True
 for o in dst.objects:
  if o:coll.objects.link(o);o.hide_render=True;o.hide_viewport=True
 v=next(o for o in s.objects if o.type=='VOLUME');v.data.filepath=str(O/'fire_f3/fire_0001.vdb');v.data.frame_start=61;v.data.frame_offset=0;v.data.frame_duration=240;v.data.is_sequence=True
 v.data.render.step_size=.012;v.data.render.clipping=.0001
 m=bpy.data.materials.new('F3 density and flame independent transfer');m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear()
 out=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeVolumePrincipled');l.new(p.outputs['Volume'],out.inputs['Volume'])
 p.inputs['Density Attribute'].default_value='';p.inputs['Temperature Attribute'].default_value='';p.inputs['Color'].default_value=(.5,.52,.55,1);p.inputs['Anisotropy'].default_value=.3;p.inputs['Temperature'].default_value=(1650 if iteration==0 else 2100);p.inputs['Emission Strength'].default_value=0
 den=n.new('ShaderNodeAttribute');den.attribute_name='density';den.name='density';mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.name='Independent smoke density';mul.inputs[1].default_value=.7;l.new(den.outputs['Fac'],mul.inputs[0]);l.new(mul.outputs[0],p.inputs['Density'])
 fl=n.new('ShaderNodeAttribute');fl.attribute_name='flame';fl.name='flame';remap=n.new('ShaderNodeMapRange');remap.name='Resolved combustion threshold';remap.clamp=True;remap.inputs['From Min'].default_value=(.025 if iteration==0 else .065);remap.inputs['From Max'].default_value=(.42 if iteration==0 else .8);remap.inputs['To Max'].default_value=1;l.new(fl.outputs['Fac'],remap.inputs['Value']);l.new(remap.outputs[0],p.inputs['Blackbody Intensity'])
 p.inputs['Blackbody Tint'].default_value=(1,.85,.6,1)
 v.data.materials.clear();v.data.materials.append(m)
 s.cycles.transparent_max_bounces=24;s.cycles.volume_bounces=2;s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX';s.cycles.volume_step_rate=1
 s.frame_start=61;s.frame_end=300;s['simulation']='F3 Mantaflow 160, 0.0225m base cells, four separated BOTH INFLOW pockets, 60-frame warm-up';s['f3_iteration']=iteration
 # Smoke rim is independently controlled and restricted to the volume via light linking.
 data=bpy.data.lights.new('Cool smoke grazing rim','AREA');data.energy=160;data.color=(.38,.55,1);data.shape='DISK';data.size=2
 rim=bpy.data.objects.new('Cool smoke grazing rim',data);s.collection.objects.link(rim);rim.location=(.5,1.8,2.6)
 from mathutils import Vector
 rim.rotation_euler=(Vector((.15,0,1.3))-rim.location).to_track_quat('-Z','Y').to_euler();data.specular_factor=.1
 receivers=bpy.data.collections.new('F3 smoke only light receivers');receivers.objects.link(v);rim.light_linking.receiver_collection=receivers
 s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
