import bpy,sys,time,json
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
args=sys.argv[sys.argv.index('--')+1:];target=args[0];frames=[int(x) for x in args[1].split(',')]
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
folder=R/'out'/target;folder.mkdir(parents=True,exist_ok=True)
for i in frames:
 s.frame_set(i+60);s.render.filepath=str(folder/f'{i:04d}.png');t=time.monotonic();bpy.ops.render.render(write_still=True);print('FRAME_DONE',i,time.monotonic()-t,flush=True)
