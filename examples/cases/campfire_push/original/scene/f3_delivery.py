"""Six OPTIX workers render a streaming, frame-complete local Mantaflow sequence."""
from pathlib import Path
import os,sys,time,json,subprocess
R=Path(__file__).resolve().parent;O=R/'out';BL='@ARGUS_BLENDER@'
if '--worker' in sys.argv:
 import bpy
 sys.path.insert(0,str(R));import make_scene as M
 worker=int(sys.argv[sys.argv.index('--worker')+1]);M.gpu()
 bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
 progress=[];start=time.monotonic()
 for i in range(worker+1,241,4):
  src=O/f'fire_f3/fire_{i:04d}.vdb'
  while not src.exists() or time.time()-src.stat().st_mtime<1:time.sleep(.5)
  path=O/f'frames/{i:04d}.png'
  if path.exists():continue
  s.frame_set(i+60);s.render.filepath=str(path);t=time.monotonic();bpy.ops.render.render(write_still=True)
  progress.append({'output':i,'seconds':time.monotonic()-t,'elapsed':time.monotonic()-start})
  (O/f'logs/f3_progress_{worker}.json').write_text(json.dumps(progress));print('F3_FRAME',i,progress[-1]['seconds'],flush=True)
else:
 env=os.environ.copy();env['TMPDIR']=str(R/'tmp');jobs=[];start=time.monotonic()
 for k in range(4):
  log=open(O/f'logs/f3_worker_{k}.log','w');p=subprocess.Popen([BL,'-b','-t','3','-P',str(R/'f3_delivery.py'),'--','--worker',str(k)],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log));time.sleep(4)
 while any(p.poll() is None for p,l in jobs):
  print('F3_PROGRESS',len(list((O/'frames').glob('*.png'))),round(time.monotonic()-start),flush=True);time.sleep(10)
 for p,l in jobs:l.close();assert p.returncode==0,p.returncode
 import delivery_driver as D
 D.validate()
 subprocess.run(['ffmpeg','-y','-framerate','24','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=width,height,r_frame_rate,nb_read_frames,duration,pix_fmt','-of','json',str(O/'video.mp4')]))
 probe.update(render_wall_seconds=time.monotonic()-start,workers=4);(O/'delivery_validation.json').write_text(json.dumps(probe,indent=2))
 subprocess.run(['@ARGUS_PYTHON@',str(R/'verify_delivery.py')],check=True)
