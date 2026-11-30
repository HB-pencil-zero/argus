import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);bpy.context.scene['configuration_hash']=C.CONFIG_HASH;bpy.context.scene['cache_root']=str(C.CACHE);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
