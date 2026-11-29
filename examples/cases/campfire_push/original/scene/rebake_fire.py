import bpy,sys,math
sys.path.insert(0,'.')
from make_scene import clear,cube,OUT
clear();s=bpy.context.scene;s.render.fps=24;s.frame_start=1;s.frame_end=300
ob=cube('Mantaflow Fire Smoke Domain',(0,0,2.1),(2.8,2.8,4.4));m=ob.modifiers.new('Mantaflow physically buoyant fire','FLUID');m.fluid_type='DOMAIN';d=m.domain_settings;d.domain_type='GAS'
d.resolution_max=144;d.cache_frame_start=1;d.cache_frame_end=300;d.cache_type='ALL';d.cache_directory=str(OUT/'cache_final');d.cache_data_format='OPENVDB';d.use_noise=False;d.use_adaptive_domain=False
d.vorticity=.6;d.flame_vorticity=1.2;d.burning_rate=1.15;d.flame_smoke=.25;d.flame_ignition=1.0;d.flame_max_temp=3.0;d.alpha=.1;d.beta=1.6;d.time_scale=.85;d.use_dissolve_smoke=True;d.dissolve_speed=90;d.use_dissolve_smoke_log=True;d.timesteps_max=4;d.timesteps_min=1
d.use_collision_border_bottom=True
for i,(x,y,z,r) in enumerate([(-.24,0,.25,.15),(.2,.08,.28,.16),(0,-.18,.28,.15),(-.05,.18,.37,.13)]):
 bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=r,location=(x,y,z));o=bpy.context.object;o.name='Combustion fuel pocket %02d'%i;o.scale=(1,1,.7);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 fm=o.modifiers.new('Gas fire smoke inflow','FLUID');fm.fluid_type='FLOW';f=fm.flow_settings;f.flow_type='BOTH';f.flow_behavior='INFLOW';f.surface_distance=1.0;f.fuel_amount=.9;f.density=.18;f.temperature=2.4;f.use_initial_velocity=True;f.velocity_coord=(.10,.02,1.0)
 for fr in range(1,302,6):f.fuel_amount=.88+.18*math.sin(fr*.19+i*1.8)+.10*math.sin(fr*.41+i);f.keyframe_insert('fuel_amount',frame=fr)
 o.hide_render=True;o.display_type='WIRE'
bpy.context.view_layer.objects.active=ob;ob.select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'simulation_final.blend'));print('BAKING corrected 144-resolution physically rising fire',flush=True);bpy.ops.fluid.bake_all();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'simulation_final.blend'));print('FINAL BAKE COMPLETE',flush=True)
