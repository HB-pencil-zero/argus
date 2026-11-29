import bpy,sys,json
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
assert len(list((C.CACHE/'playback').glob('fire_*.vdb')))==240
for o in s.objects:
 for m in o.modifiers:
  if m.type=='FLUID' and m.fluid_type=='DOMAIN':
   d=m.domain_settings;d.cache_directory=str(C.CACHE/'raw');d.cache_frame_pause_data=300;d.has_cache_baked_data=True
s['collision_proxy_note']='19 closed conservative convex hulls; timber surface consumed inward by 3.5–12.5 percent radius; bark relief <=4mm'
s['cache_storage']='External RAM cache; regenerate via make_scene.py --stage hearth-regenerate if removed'
s.render.filepath=str(R/'out/frames/');s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
