import bpy
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
s.cycles.samples=48;s.cycles.adaptive_threshold=.35;s.cycles.adaptive_min_samples=8
s['f3_sampling']='48 maximum samples; OPTIX denoise; adaptive .35 min8 to finish under hard wall clock on contended GPU'
bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
