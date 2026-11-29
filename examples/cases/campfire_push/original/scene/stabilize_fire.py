import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT
bpy.ops.wm.open_mainfile(filepath=str(OUT/'simulation_final.blend'));s=bpy.context.scene;s.frame_set(1);o=bpy.data.objects['Mantaflow Fire Smoke Domain'];d=o.modifiers[0].domain_settings
d.cache_directory=str(OUT/'cache_stable');d.cache_type='ALL';d.resolution_max=128;d.vorticity=0;d.flame_vorticity=.06;d.beta=1.0;d.alpha=.1;d.burning_rate=1.5;d.timesteps_max=8;d.timesteps_min=1;d.flame_smoke=.35;d.time_scale=.8
for ob in s.objects:
 for m in ob.modifiers:
  if m.type=='FLUID' and m.fluid_type=='FLOW':m.flow_settings.temperature=1.5;m.flow_settings.velocity_coord=(.08,.015,.6)
bpy.context.view_layer.objects.active=o;o.select_set(True);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'simulation_stable.blend'));print('BAKING low-vorticity stable combustion',flush=True);bpy.ops.fluid.bake_all();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'simulation_stable.blend'));print('STABLE BAKE COMPLETE',flush=True)
