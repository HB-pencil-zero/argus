import os, sys, subprocess, json, time
ROOT=os.path.dirname(os.path.abspath(__file__))
BLENDER='@ARGUS_BLENDER@'
mode=sys.argv[1]
folder='out/frames' if mode=='final' else 'out/preview/'+mode
workers=6 if mode=='final' else 4
os.makedirs(ROOT+'/'+folder,exist_ok=True)
started=time.time()
if mode=='final':
 json.dump({'start_epoch':started,'samples':48,'workers':workers,'device':'OPTIX','gpu':os.environ.get('CUDA_VISIBLE_DEVICES'),'floor_repair_revision':3,'frame_ranges':[[1+i*240//workers,(i+1)*240//workers] for i in range(workers)]},open(ROOT+'/out/render_manifest.json','w'),indent=2)
jobs=[]
for worker in range(workers):
 frames=list(range(1+worker*240//workers,1+(worker+1)*240//workers)) if mode=='final' else [[1],[80],[159],[240]][worker]
 span=[','.join(map(str,frames))] if len(frames)>1 else [str(frames[0]),str(frames[0])]
 env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v64_vase_shatter_r0_g2_g0';env['OMP_NUM_THREADS']='6'
 log=open(ROOT+'/out/floor_'+mode+'_worker_%d.log'%worker,'w')
 cmd=[BLENDER,'-b',ROOT+'/out/scene.blend','-t','6','-P',ROOT+'/make_scene.py','--','render',folder]+span
 jobs.append(subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT))
print('Launched',mode,workers,'OPTIX workers on GPU',os.environ.get('CUDA_VISIBLE_DEVICES'),flush=True)
for job in jobs:
 if job.wait():raise RuntimeError('Render failed')
print('Finished',mode,'in',round(time.time()-started,1),'seconds',flush=True)
if mode=='final':
 subprocess.run(['@ARGUS_PYTHON@',ROOT+'/deliver.py'],check=True)
else:
 report=subprocess.check_output(['@ARGUS_PYTHON@',ROOT+'/lookdev_inspect.py',ROOT+'/'+folder,'--out',ROOT+'/'+folder],text=True)
 open(ROOT+'/'+folder+'/inspection.json','w').write(report)
 print(report,flush=True)
