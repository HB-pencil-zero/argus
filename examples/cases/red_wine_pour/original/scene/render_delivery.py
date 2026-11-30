import subprocess,os,json,time
b='@ARGUS_BLENDER@';jobs=[];start=time.monotonic()
for i,(lo,hi) in enumerate([(1,60),(61,120),(121,180),(181,240)]):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i%2);env['TMPDIR']='@ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0';env['OMP_NUM_THREADS']='3'
 log=open('out/repair_render_worker_'+str(i)+'.log','w');p=subprocess.Popen([b,'-b','-t','3','-P','make_scene.py','--','render','--frames',f'{lo}:{hi}','--folder','frames','--samples','96'],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log));print('WORKER',i,p.pid,lo,hi,flush=True)
for p,l in jobs:
 assert p.wait()==0,p.pid
 l.close()
r={'render_seconds':time.monotonic()-start,'workers':4,'gpu_devices':[0,1],'samples':96}
print('RENDER_COMPLETE',r,flush=True)
subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i','out/frames/%04d.png','-frames:v','240','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart','out/video.mp4'],check=True)
r['render_encode_seconds']=time.monotonic()-start;json.dump(r,open('out/render_timing.json','w'),indent=2)
subprocess.run(['@ARGUS_PYTHON@','lookdev_inspect.py','out/frames','--out','out/preview'],check=True,stdout=open('out/final_lookdev_metrics.json','w'))
subprocess.run([b,'-b','-t','2','-P','make_scene.py','--','verify'],check=True,stdout=open('out/repair_delivery_verification.log','w'),stderr=subprocess.STDOUT)
print('DELIVERY_VERIFIED',flush=True)
