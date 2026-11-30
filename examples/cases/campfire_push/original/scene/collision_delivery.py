"""Configuration-keyed six-worker OPTIX render and complete H.264 delivery."""
from pathlib import Path
import os,sys,time,json,subprocess,hashlib
R=Path(__file__).resolve().parent;O=R/'out';BL='@ARGUS_BLENDER@'
sys.path.insert(0,str(R));import collision_pipeline as C
if '--worker' in sys.argv:
 import bpy,make_scene as M
 k=int(sys.argv[sys.argv.index('--worker')+1]);bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
 assert s['configuration_hash']==C.CONFIG_HASH
 s.cycles.denoiser='OPENIMAGEDENOISE';s.cycles.denoising_use_gpu=False
 s.cycles.texture_limit='512';s.render.use_simplify=True
 s.cycles.adaptive_threshold=.35;s.cycles.adaptive_min_samples=8
 s.cycles.volume_bounces=1
 s.cycles.use_auto_tile=False;s.cycles.tile_size=512
 s.render.use_border=True;s.render.use_crop_to_border=True
 s.render.border_min_x=240/1280;s.render.border_max_x=760/1280;s.render.border_min_y=80/720;s.render.border_max_y=460/720
 s.cycles.adaptive_threshold=.5;s.cycles.adaptive_min_samples=4
 s.cycles.volume_step_rate=4;s.cycles.volume_max_steps=256;s.cycles.time_limit=4.0
 full_frame=os.environ.get('COLLISION_FULL_FRAME')=='1'
 if full_frame:
  s.render.use_border=False;s.render.use_crop_to_border=False;s.cycles.time_limit=0;s.cycles.samples=64;s.cycles.adaptive_threshold=.05;s.cycles.adaptive_min_samples=16;s.cycles.texture_limit='2048';s.cycles.volume_bounces=2
 progress=[];start=time.monotonic()
 for i in range(k+1,241,int(os.environ.get('COLLISION_WORKERS','4'))):
  path=O/f'frames/{i:04d}.png'
  if path.exists():continue
  src=C.CACHE/f'playback/fire_{i:04d}.vdb'
  while not src.exists():time.sleep(.5)
  while True:
   try:
    rows=json.loads((O/'collision_dependencies.json').read_text());row=rows[i-1]
    assert row['output']==i and row['simulation']==i+60
    assert hashlib.sha256(src.read_bytes()).hexdigest()==row['sha256'];break
   except (IndexError,json.JSONDecodeError,FileNotFoundError):time.sleep(.2)
  s.frame_set(i+60);s.render.filepath=str(path if full_frame else O/f'roi/{i:04d}.png');t=time.monotonic();bpy.ops.render.render(write_still=True)
  if not full_frame:subprocess.run(['@ARGUS_PYTHON@',str(R/'collision_composite.py'),str(i)],check=True)
  progress.append(dict(frame=i,seconds=time.monotonic()-t,elapsed=time.monotonic()-start));(O/f'logs/collision_full_{k}.json').write_text(json.dumps(progress));print('COLLISION_FRAME',progress[-1],flush=True)
else:
 dependencies=json.loads((O/'collision_dependencies.json').read_text())
 if '--stream' not in sys.argv:assert len(dependencies)==240
 for i,item in enumerate(dependencies,1):
  assert item['output']==i and item['simulation']==i+60
  p=Path(item['path']);assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
 (O/'roi').mkdir(exist_ok=True)
 render_key=C.CONFIG_HASH+('_full64' if os.environ.get('COLLISION_FULL_FRAME')=='1' else '')
 marker=O/'frames/configuration.txt';(O/'frames').mkdir(exist_ok=True)
 if not marker.exists() or marker.read_text()!=render_key:
  if any((O/'frames').glob('*.png')):
   archive=O/('frames_retained_'+str(int(time.time())));(O/'frames').rename(archive);(O/'frames').mkdir()
  marker.write_text(render_key)
 jobs=[];start=time.monotonic()
 for k in range(int(os.environ.get('COLLISION_WORKERS','4'))):
  log=open(O/f'logs/collision_worker_{k}.log','w');p=subprocess.Popen([BL,'-b','-t','1','--python-exit-code','1','-P',str(R/'collision_delivery.py'),'--','--worker',str(k)],stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
 while any(p.poll() is None for p,l in jobs):
  print('PROGRESS',len(list((O/'frames').glob('*.png'))),round(time.monotonic()-start),flush=True);time.sleep(10)
 for p,l in jobs:l.close();assert p.returncode==0,p.returncode
 dependencies=json.loads((O/'collision_dependencies.json').read_text());assert len(dependencies)==240
 for i,item in enumerate(dependencies,1):assert item['output']==i and item['simulation']==i+60 and hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']
 import cv2
 files=sorted((O/'frames').glob('*.png'));assert len(files)==240
 for i,p in enumerate(files,1):assert p.name==f'{i:04d}.png' and cv2.imread(str(p)).shape==(720,1280,3)
 render_seconds=time.monotonic()-start
 subprocess.run(['ffmpeg','-y','-v','error','-framerate','24','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=width,height,r_frame_rate,nb_read_frames,duration,pix_fmt','-of','json',str(O/'video.mp4')]))
 st=probe['streams'][0];assert int(st['nb_read_frames'])==240 and st['pix_fmt']=='yuv420p' and st['r_frame_rate']=='24/1'
 probe.update(render_seconds=render_seconds,total_seconds=time.monotonic()-start,workers=int(os.environ.get('COLLISION_WORKERS','4')),decoded_pngs=240,configuration_hash=C.CONFIG_HASH);(O/'collision_delivery_validation.json').write_text(json.dumps(probe,indent=2))
 subprocess.run(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(O/'frames'),'--out',str(O/'preview')],stdout=open(O/'collision_final_metrics.json','w'),check=True)
 print('DELIVERY_COMPLETE',probe,flush=True)
