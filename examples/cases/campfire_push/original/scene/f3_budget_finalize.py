import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
s.cycles.use_auto_tile=True;s.cycles.tile_size=256;s.cycles.adaptive_threshold=.1;s.cycles.adaptive_min_samples=8;s.cycles.samples=64
v=next(o for o in s.objects if o.type=='VOLUME');v.data.materials[0].node_tree.nodes.get('Independent smoke density').inputs[1].default_value=.8
bpy.data.lights['Cool smoke grazing rim'].energy=160
s['f3_memory_budget']='256px tiling; 64 max samples, adaptive threshold .1 min8; four workers after shared-device OOM'
M.gpu();s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
