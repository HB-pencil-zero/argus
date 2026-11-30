import bpy,sys,time,json,os
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
args=sys.argv[sys.argv.index('--')+1:];folder=args[0];frames=[int(x) for x in args[1].split(',')]
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
if len(args)>2 and args[2]=='1080':s.render.resolution_x=1920;s.render.resolution_y=1080
progress=[];start=time.monotonic()
for i in frames:
 s.frame_set(i+60);s.render.filepath=str(R/'out'/folder/f'{i:04d}.png');t=time.monotonic();bpy.ops.render.render(write_still=True)
 progress.append(dict(frame=i,seconds=time.monotonic()-t,elapsed=time.monotonic()-start))
 (R/'out/logs'/('floor_progress_'+folder.replace('/','_')+'_'+str(frames[0])+'.json')).write_text(json.dumps(progress));print('FLOOR_FRAME',progress[-1],flush=True)
