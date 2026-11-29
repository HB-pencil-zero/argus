import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/simulation_stable.blend'),load_ui=False)
s=bpy.context.scene;s.frame_set(1)
o=bpy.data.objects['Mantaflow Fire Smoke Domain'];d=o.modifiers[0].domain_settings
d.cache_directory=str(R/'tmp/cache_refined');d.cache_type='ALL';d.cache_frame_offset=0
d.resolution_max=112;d.vorticity=.07;d.flame_vorticity=.16;d.burning_rate=.95;d.beta=1;d.alpha=.1;d.timesteps_max=8;d.time_scale=.85
for ob in s.objects:
 for m in ob.modifiers:
  if m.type=='FLUID' and m.fluid_type=='FLOW':
   m.flow_settings.velocity_coord=(.10,.025,.7);m.flow_settings.temperature=1.8
bpy.context.view_layer.objects.active=o;o.select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/simulation_refined.blend'))
print('BAKE START',flush=True);bpy.ops.fluid.bake_all();bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/simulation_refined.blend'));print('BAKE COMPLETE',flush=True)
