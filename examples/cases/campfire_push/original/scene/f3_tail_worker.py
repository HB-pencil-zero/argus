import bpy,sys,time
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
for i in range(240,180,-1):
 p=R/f'out/frames/{i:04d}.png'
 if p.exists():continue
 s.frame_set(i+60);s.render.filepath=str(p);bpy.ops.render.render(write_still=True);print('F3_TAIL',i,flush=True)
