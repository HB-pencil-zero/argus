"""Four independent OPTIX GPU workers; logs and delivery only in workspace."""
import os,subprocess,time,json
ROOT=os.path.dirname(os.path.abspath(__file__));os.chdir(ROOT)
B='@ARGUS_BLENDER@'
workers=[]
for i,(lo,hi) in enumerate([(1,60),(61,120),(121,180),(181,240)]):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i%2);env['OMP_NUM_THREADS']='3';env['TMPDIR']='@ARGUS_TMP@/argus_v62_red_wine_pour_r0'
 log=open(f'out/render_worker_{i}.log','w');p=subprocess.Popen([B,'-b','-t','3','-P','make_scene.py','--','render','--frames',f'{lo}:{hi}','--folder','frames','--samples','96'],env=env,stdout=log,stderr=subprocess.STDOUT);workers.append((p,log));print('WORKER',i,p.pid,lo,hi,flush=True)
for p,l in workers:
 rc=p.wait();l.close()
 if rc:raise RuntimeError(f'Worker {p.pid} failed: {rc}')
print('ALL_FRAMES_RENDERED',flush=True)
subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i','out/frames/%04d.png','-frames:v','240','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart','out/video.mp4'],check=True)
print('VIDEO_ENCODED',flush=True)
