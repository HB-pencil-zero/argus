"""Task-local resumable six-worker render, strict image validation and encoding."""
from pathlib import Path
import os,subprocess,time,json,sys
import cv2
R=Path(__file__).resolve().parent;O=R/'out'
BLENDER='@ARGUS_BLENDER@'
env=os.environ.copy();env['TMPDIR']=str(R/'tmp')
assert env.get('CUDA_VISIBLE_DEVICES'), 'GPU allocation is required'

def validate():
 paths=sorted((O/'frames').glob('[0-9][0-9][0-9][0-9].png'))
 assert len(paths)==240,len(paths)
 for i,p in enumerate(paths,1):
  assert p.name==f'{i:04d}.png'
  im=cv2.imread(str(p));assert im is not None and im.shape==(720,1280,3),p
 return paths

def run():
 cache=json.loads((O/'f3_cache_validation.json').read_text())
 assert len(cache)==240 and len({x['sha256'] for x in cache})==240
 begun=time.monotonic();jobs=[]
 for k in range(6):
  a=k*40+1;b=(k+1)*40
  log=open(O/f'logs/worker_{k}.log','w')
  proc=subprocess.Popen([BLENDER,'-b','-t','4','-P',str(R/'make_scene.py'),'--','--stage','render','--start',str(a),'--end',str(b)],cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT)
  jobs.append((proc,log))
 while any(p.poll() is None for p,l in jobs):
  time.sleep(10)
  n=len(list((O/'frames').glob('*.png')))
  print(json.dumps({'completed':n,'elapsed':round(time.monotonic()-begun,1)}),flush=True)
 for p,l in jobs:
  l.close();assert p.returncode==0,p.returncode
 validate()
 elapsed=time.monotonic()-begun
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(O/'frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(O/'video.mp4')],check=True)
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=width,height,r_frame_rate,nb_read_frames,duration,pix_fmt','-of','json',str(O/'video.mp4')]))
 v=probe['streams'][0];assert (v['width'],v['height'],v['r_frame_rate'],v['nb_read_frames'])==(1280,720,'24/1','240');assert abs(float(v['duration'])-10)<.01
 probe['render_wall_seconds']=round(elapsed,3);probe['workers']=6
 (O/'delivery_validation.json').write_text(json.dumps(probe,indent=2));print(json.dumps(probe),flush=True)
 subprocess.run(['@ARGUS_PYTHON@',str(R/'verify_delivery.py')],check=True)
if __name__=='__main__':run()
