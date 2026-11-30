import bpy,sys,time
from pathlib import Path
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R));import make_scene as m
args=sys.argv[sys.argv.index('--')+1:];iteration=args[0];frames=[int(x) for x in args[1:]]
for i in frames:
 while not (R/f'out/fire_f3/fire_{i:04d}.vdb').exists():time.sleep(1)
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);m.gpu();s=bpy.context.scene
out=R/'out/preview'/iteration;out.mkdir(parents=True,exist_ok=True)
for i in frames:
 s.frame_set(i+60);s.render.filepath=str(out/f'{i:04d}.png');t=time.monotonic();bpy.ops.render.render(write_still=True);print('F3_PREVIEW',i,time.monotonic()-t,flush=True)
