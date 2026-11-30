import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
s.render.use_simplify=True;s.cycles.texture_limit='1024';s.cycles.use_auto_tile=False
s.cycles.adaptive_threshold=.12;s.cycles.adaptive_min_samples=8;s.cycles.volume_bounces=1
s.cycles.diffuse_bounces=2;s.cycles.glossy_bounces=2;s.cycles.transmission_bounces=4;s.cycles.max_bounces=6
v=next(o for o in s.objects if o.type=='VOLUME');v.data.render.step_size=.04;v.data.materials[0].cycles.volume_step_rate=1.5
bpy.data.objects['Cool smoke grazing rim'].hide_render=True
s['f3_performance_tradeoffs']='1024 texture memory cap, distance volume sampling .12m maximum steps, single volume scatter,64 max/adaptive .12 min8; original practicals preserved'
M.gpu();s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
