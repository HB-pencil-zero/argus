import bpy,sys,time
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
s.frame_set(61);s.render.filepath=str(R/'out/frames/0001.png');bpy.ops.render.render(write_still=True)
s.cycles.time_limit=15
s.frame_set(180);s.render.resolution_x=1920;s.render.resolution_y=1080;s.render.filepath=str(R/'out/hero_1080.png');bpy.ops.render.render(write_still=True)
