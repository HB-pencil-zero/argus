import os, subprocess, time, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
TMP='@ARGUS_TMP@/argus_v64_domino_r0_g0_g0'
BLENDER='@ARGUS_BLENDER@'
start=time.monotonic();jobs=[]
for gpu,first,last in [(0,1,78),(2,79,156),(3,157,234),(1,235,240)]:
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(gpu);env['TMPDIR']=TMP
 log=open(ROOT/'out'/('final_gpu%d.log'%gpu),'w')
 process=subprocess.Popen([BLENDER,'-b',str(ROOT/'out/scene.blend'),'-t','6','-P',str(ROOT/'make_scene.py'),'--','--render',str(first),str(last)],env=env,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT)
 jobs.append((process,log,gpu,first,last))
json.dump({'jobs':[{'pid':p.pid,'gpu':g,'first':a,'last':b} for p,l,g,a,b in jobs]},open(ROOT/'out/final_jobs.json','w'),indent=2)
for p,log,gpu,first,last in jobs:
 code=p.wait();log.close()
 if code:raise RuntimeError('GPU %s failed %s'%(gpu,code))
render_seconds=time.monotonic()-start
subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',str(ROOT/'out/frames/%04d.png'),'-frames:v','240','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(ROOT/'out/video.mp4')],stdout=open(ROOT/'out/final_encode.log','w'),stderr=subprocess.STDOUT,check=True)
with open(ROOT/'out/final_lookdev.json','w') as log:
 subprocess.run(['@ARGUS_PYTHON@',str(ROOT/'lookdev_inspect.py'),str(ROOT/'out/frames'),'--out',str(ROOT/'out/preview')],stdout=log,check=True)
json.dump({'render_seconds':render_seconds,'render_encode_inspect_seconds':time.monotonic()-start},open(ROOT/'out/final_timing.json','w'),indent=2)
print('FINAL SEQUENCE COMPLETE',render_seconds,flush=True)
