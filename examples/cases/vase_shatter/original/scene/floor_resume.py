import os, subprocess, re, signal, time, json
import cv2
ROOT=os.path.dirname(os.path.abspath(__file__))
BLENDER='@ARGUS_BLENDER@'
pattern='^'+re.escape(BLENDER)+' -b '+re.escape(ROOT+'/out/scene.blend')+' -t 6 -P '+re.escape(ROOT+'/make_scene.py')+' -- render out/frames [0-9,]+( [0-9]+)?$'
result=subprocess.run(['pgrep','-f',pattern],text=True,stdout=subprocess.PIPE)
pids=[int(p) for p in result.stdout.splitlines()]
for pid in pids:os.kill(pid,signal.SIGTERM)
for pid in pids:
 for attempt in range(100):
  try:os.kill(pid,0)
  except ProcessLookupError:break
  time.sleep(.1)
manifest=json.load(open(ROOT+'/out/render_manifest.json'))
remaining=[]
for frame in range(1,241):
 path=ROOT+'/out/frames/%04d.png'%frame
 im=cv2.imread(path) if os.path.exists(path) else None
 if im is None or im.shape!=(720,1280,3) or os.stat(path).st_mtime<manifest['start_epoch']:remaining.append(frame)
manifest['balanced_resume']={'epoch':time.time(),'completed_before_resume':240-len(remaining),'remaining_frames':remaining,'workers':6,'samples':48,'scene_unchanged':True,'stopped_owned_pids':pids}
json.dump(manifest,open(ROOT+'/out/render_manifest.json','w'),indent=2)
jobs=[]
for worker in range(6):
 frames=remaining[worker::6]
 if not frames:continue
 span=[','.join(map(str,frames))] if len(frames)>1 else [str(frames[0]),str(frames[0])]
 env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v64_vase_shatter_r0_g2_g0';env['OMP_NUM_THREADS']='6'
 jobs.append(subprocess.Popen([BLENDER,'-b',ROOT+'/out/scene.blend','-t','6','-P',ROOT+'/make_scene.py','--','render','out/frames']+span,env=env,stdout=open(ROOT+'/out/floor_balanced_worker_%d.log'%worker,'w'),stderr=subprocess.STDOUT))
print('Balanced resume',len(remaining),'frames across',len(jobs),'OPTIX workers',flush=True)
for job in jobs:
 if job.wait():raise RuntimeError('Balanced render failed')
manifest=json.load(open(ROOT+'/out/render_manifest.json'));manifest['render_finished_epoch']=time.time();manifest['render_elapsed_seconds']=time.time()-manifest['start_epoch'];json.dump(manifest,open(ROOT+'/out/render_manifest.json','w'),indent=2)
subprocess.run(['@ARGUS_PYTHON@',ROOT+'/deliver.py'],check=True)
print('Balanced rendering and encoding complete',flush=True)
