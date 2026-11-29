"""Fresh full-frame OPTIX delivery; no plates, borders, time limits or sample shortcuts."""
import os,sys,time,json,subprocess,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';BL='@ARGUS_BLENDER@'
if '--worker' in sys.argv:
 import bpy
 sys.path.insert(0,str(R));import make_scene as M
 k=int(sys.argv[sys.argv.index('--worker')+1]);bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
 assert not s.render.use_border and s.cycles.time_limit==0 and s.cycles.adaptive_min_samples>=48
 cache=Path(s['cache_root']);rows=[]
 for i in range(k*40+1,(k+1)*40+1):
  dest=O/f'frames/{i:04d}.png'
  if dest.exists():continue
  assert (cache/f'playback/fire_{i:04d}.vdb').is_file()
  s.frame_set(i+60);s.render.filepath=str(dest);t=time.monotonic();bpy.ops.render.render(write_still=True)
  rows.append({'frame':i,'seconds':time.monotonic()-t});(O/f'logs/hearth_worker_{k}.json').write_text(json.dumps(rows));print('FRAME_DONE',rows[-1],flush=True)
else:
 start=time.monotonic();jobs=[];env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v62_campfire_push_r1_m1';env['OMP_NUM_THREADS']='3'
 if '--resume' not in sys.argv:
  if (O/'frames').exists():
   archive=O/'frames_before_hearth'
   if archive.exists():archive=O/('frames_before_hearth_'+str(int(time.time())))
   (O/'frames').rename(archive)
  (O/'frames').mkdir()
 for k in range(6):
  log=open(O/f'logs/hearth_worker_{k}.log','w');p=subprocess.Popen([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'hearth_delivery.py'),'--','--worker',str(k)],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
 while any(p.poll() is None for p,l in jobs):
  print('PROGRESS',len(list((O/'frames').glob('*.png'))),round(time.monotonic()-start),flush=True);time.sleep(10)
 for p,l in jobs:l.close();assert p.returncode==0,p.returncode
 import cv2,numpy as np
 paths=sorted((O/'frames').glob('*.png'));assert len(paths)==240
 hashes=[];delta=[];prev=None;clips=[]
 for i,p in enumerate(paths,1):
  assert p.name==f'{i:04d}.png';im=cv2.imread(str(p));assert im.shape==(720,1280,3);hashes.append(hashlib.sha256(p.read_bytes()).hexdigest());clips.append(float((cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)>=250).mean()*100))
  if prev is not None:delta.append(float(np.abs(im.astype(np.float32)-prev).mean()))
  prev=im.astype(np.float32)
 assert len(set(hashes))==240 and min(delta)>0
 render_seconds=time.monotonic()-start
 subprocess.run(['ffmpeg','-y','-v','error','-framerate','24','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=width,height,r_frame_rate,nb_read_frames,duration,pix_fmt','-of','json',str(O/'video.mp4')]))
 st=probe['streams'][0];assert int(st['nb_read_frames'])==240 and st['pix_fmt']=='yuv420p' and st['r_frame_rate']=='24/1'
 probe.update(render_seconds=render_seconds,total_seconds=time.monotonic()-start,workers=6,unique_frames=240,adjacent_min=min(delta),adjacent_quartiles=[float(x.mean()) for x in np.array_split(np.array(delta),4)],max_white_clip_percent=max(clips))
 (O/'hearth_delivery_validation.json').write_text(json.dumps(probe,indent=2))
 subprocess.run(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(O/'frames'),'--out',str(O/'preview')],stdout=open(O/'hearth_final_metrics.json','w'),check=True)
 print('DELIVERY_COMPLETE',probe,flush=True)
