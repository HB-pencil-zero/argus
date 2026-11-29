import os,sys,subprocess,json,time,re,signal
from pathlib import Path
import cv2
root=os.path.dirname(os.path.abspath(__file__))
blender='@ARGUS_BLENDER@'
pattern='^'+re.escape(blender)+' -b '+re.escape(root+'/out/scene.blend')+' -P '+re.escape(root+'/make_scene.py')+' -- render out/frames [0-9,]+( [0-9]+)?$'
result=subprocess.run(['pgrep','-f',pattern],stdout=subprocess.PIPE,text=True)
pids=[int(line) for line in result.stdout.splitlines()]
for pid in pids:os.kill(pid,signal.SIGTERM)
for pid in pids:
 for attempt in range(50):
  try:os.kill(pid,0)
  except ProcessLookupError:break
  time.sleep(.1)
subprocess.run([blender,'-b',root+'/out/scene.blend','-t','6','-P',root+'/volume_delivery.py'],check=True,stdout=open(root+'/out/volume_delivery.log','w'),stderr=subprocess.STDOUT)
manifest=json.load(open(root+'/out/render_manifest.json'))
remaining=[]
for frame in range(1,241):
 path=Path(root+'/out/frames/%04d.png'%frame)
 image=cv2.imread(str(path)) if path.exists() else None
 if image is None or image.shape!=(720,1280,3) or path.stat().st_mtime<manifest['start_epoch']:remaining.append(frame)
manifest.setdefault('resume_history',[]).append({'epoch':manifest.get('resume_epoch'),'frames':manifest.get('resumed_frames',[]),'samples':manifest.get('samples',64),'workers':manifest.get('workers',6)})
manifest.update(resume_epoch=time.time(),resumed_frames=remaining,volume_step_rate=12,samples=48,workers=6)
json.dump(manifest,open(root+'/out/render_manifest.json','w'),indent=2)
jobs=[]
for worker in range(6):
 frames=remaining[worker::6]
 if not frames:continue
 span=[','.join(map(str,frames))] if len(frames)>1 else [str(frames[0]),str(frames[0])]
 log=open(root+'/out/resume_worker_%d.log'%worker,'w')
 env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v64_vase_shatter_r0_g2_g0';env['OMP_NUM_THREADS']='6'
 jobs.append(subprocess.Popen([blender,'-b',root+'/out/scene.blend','-P',root+'/make_scene.py','--','render','out/frames']+span,stdout=log,stderr=subprocess.STDOUT,env=env))
print('Resumed',len(remaining),'frames across',len(jobs),'OPTIX workers',flush=True)
for job in jobs:
 if job.wait():raise RuntimeError('Resumed renderer failed')
subprocess.run(['@ARGUS_PYTHON@',root+'/deliver.py'],check=True)
