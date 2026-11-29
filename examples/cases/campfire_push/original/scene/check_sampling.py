import bpy
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=str(Path(__file__).resolve().parent/'out/scene.blend'))
s=bpy.context.scene
print('ADAPTIVE',s.cycles.use_adaptive_sampling,s.cycles.adaptive_threshold,s.cycles.adaptive_min_samples,flush=True)
