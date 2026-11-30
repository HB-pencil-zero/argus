"""Six OPTIX GPU workers, complete PNG validation and H.264 encoding."""
from pathlib import Path
import os,sys,time,json,subprocess
R=Path(__file__).resolve().parent;O=R/'out';BL='@ARGUS_BLENDER@';TMP=Path('@ARGUS_TMP@/argus_v62_campfire_push_r0_m2')
if '--worker' in sys.argv:
 import bpy
 sys.path.insert(0,str(R));import make_scene as M
 k=int(sys.argv[sys.argv.index('--worker')+1]);bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
 progress=[];start=time.monotonic()
 for i in range(k*40+1,(k+1)*40+1):
  path=O/f'frames/{i:04d}.png'
  if path.exists():continue
  s.frame_set(i+60);s.render.filepath=str(path);t=time.monotonic();bpy.ops.render.render(write_still=True)
  progress.append(dict(frame=i,seconds=time.monotonic()-t,elapsed=time.monotonic()-start));(O/f'logs/corridor_full_{k}.json').write_text(json.dumps(progress));print('CORRIDOR_FRAME',progress[-1],flush=True)
else:
 env=os.environ.copy();env['TMPDIR']=str(TMP);jobs=[];start=time.monotonic()
 for k in range(6):
  log=open(O/f'logs/corridor_worker_{k}.log','w');p=subprocess.Popen([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'corridor_delivery.py'),'--','--worker',str(k)],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
 while any(p.poll() is None for p,l in jobs):
  print('PROGRESS',len(list((O/'frames').glob('*.png'))),round(time.monotonic()-start),flush=True);time.sleep(10)
 for p,l in jobs:l.close();assert p.returncode==0,p.returncode
 import cv2
 files=sorted((O/'frames').glob('*.png'));assert len(files)==240
 for i,p in enumerate(files,1):
  assert p.name==f'{i:04d}.png';im=cv2.imread(str(p));assert im is not None and im.shape==(720,1280,3)
 render_seconds=time.monotonic()-start
 subprocess.run(['ffmpeg','-y','-v','error','-framerate','24','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=width,height,r_frame_rate,nb_read_frames,duration,pix_fmt','-of','json',str(O/'video.mp4')]))
 stream=probe['streams'][0];assert int(stream['nb_read_frames'])==240 and stream['pix_fmt']=='yuv420p' and stream['r_frame_rate']=='24/1'
 probe.update(render_seconds=render_seconds,total_seconds=time.monotonic()-start,workers=6,decoded_pngs=240);(O/'corridor_delivery_validation.json').write_text(json.dumps(probe,indent=2))
 subprocess.run(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(O/'frames'),'--out',str(O/'preview')],stdout=open(O/'corridor_final_metrics.json','w'),check=True)
 print('DELIVERY_COMPLETE',probe,flush=True)
