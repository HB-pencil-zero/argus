import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
v=next(o for o in s.objects if o.type=='VOLUME');m=v.data.materials[0];m.cycles.volume_sampling='DISTANCE';m.cycles.volume_step_rate=.5;v.data.render.step_size=.0225
s.cycles.volume_step_rate=2;s.cycles.volume_max_steps=256
# Source rig metadata describes all 300 frames, matching the live resumed bake.
for o in s.objects:
 for mod in o.modifiers:
  if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':mod.domain_settings.cache_frame_end=300
s['f3_transfer']='density x 2.2; flame remap .28-.92 squared x4.8; Blackbody color 1750K; separate smoke rim450W'
M.gpu();s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
