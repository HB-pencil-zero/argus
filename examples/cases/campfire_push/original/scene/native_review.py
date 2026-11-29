import bpy,sys,json
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R))
from make_scene import gpu
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'));s=bpy.context.scene;gpu();s.frame_set(180)
s.render.filepath=str(R/'out/preview/0120.png');bpy.ops.render.render(write_still=True)
(R/'out/preview/native').mkdir(exist_ok=True);s.render.resolution_x=1920;s.render.resolution_y=1080;s.render.filepath=str(R/'out/preview/native/frame120_native1080.png');bpy.ops.render.render(write_still=True)
