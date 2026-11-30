import bpy,runpy,json
from pathlib import Path
root=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'))
ns=runpy.run_path(str(root/'make_scene.py'));cache=ns['CACHE']
for ob in bpy.data.objects:
 if 'physics_cache' in ob:ob['physics_cache']=str(cache/Path(ob['physics_cache']).name)
bpy.context.scene['F1_cache_precision']='Float64 terrain and seeded value-noise evaluation; float32 storage; grass root surface offset .006 m'
bpy.context.scene['F1_delivery']='240 frames 1280x720 24fps; 64 samples Cycles OPTIX; six workers across four GPUs; GPU 1 contention recovered on GPUs 2/3'
bpy.context.scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'out/scene.blend'))
