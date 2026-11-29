import bpy,sys,time,json
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';sys.path.insert(0,str(R));import make_scene as M
args=sys.argv[sys.argv.index('--')+1:];frames=[int(x) for x in args]
bpy.ops.wm.open_mainfile(filepath=str(O/'scene_candidate.blend'),load_ui=False);M.gpu();s=bpy.context.scene
for i in frames:
 t=time.monotonic();s.frame_set(i+60);s.render.filepath=str(O/f'preview/{i:04d}.png');bpy.ops.render.render(write_still=True);print('PREVIEW_TIME',i,time.monotonic()-t,flush=True)
