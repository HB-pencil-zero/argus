import bpy,runpy,json
from pathlib import Path
root=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'))
ns=runpy.run_path(str(root/'make_scene.py'));s=bpy.context.scene
old=s.render.filepath;s.render.filepath=str(root/'out/frames/')+'/'
s['F2_Repair']='Separate subdivided shell, recessed doors, 6 mm optical panes, interior and crew, recessed intakes, aircraft-space paint and shared coating'
s['F2_preserved']='Camera, world, lights, root flight, rotors, skids and terrain verified by hashes'
s['Cache_directory']=str(ns['CACHE'])
s['F2_reproduction']='make_scene.py pipeline --samples 64 --workers 6; missing RAM physics rebuilt deterministically'
ns['setup_render'](64);bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(ns['update_physics']);s.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=str(root/'out/scene.blend'))
print(json.dumps({'old_render_filepath':old,'render_filepath':s.render.filepath,'volume_paths':[v.filepath for v in bpy.data.volumes],'loader':bpy.data.texts['cached_physics_loader.py'].as_string()},indent=2))
