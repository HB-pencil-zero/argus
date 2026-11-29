import os, sys, subprocess, time, json
ROOT=os.path.dirname(os.path.abspath(__file__))
BLENDER='@ARGUS_BLENDER@'
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m2'
mode=sys.argv[1];final=mode=='final'
folder='out/frames' if final else 'out/preview/'+mode
os.makedirs(ROOT+'/'+folder,exist_ok=True)
frames=list(range(1,241)) if final else list(map(int,(sys.argv[3] if len(sys.argv)>3 else '1,80,100,159,240').split(',')))
workers=6 if final else min(4,len(frames));started=time.time()
if final:json.dump({'start_epoch':started,'samples':48,'workers':workers,'device':'OPTIX','gpu':os.environ.get('CUDA_VISIBLE_DEVICES'),'gallery_revision':3,'frames':frames},open(ROOT+'/out/render_manifest.json','w'),indent=2)
jobs=[]
for worker in range(workers):
    assigned=frames[worker::workers]
    scene=TMP+'/baseline.blend' if mode in ['gallery_neutral_baseline', 'gallery_matched_baseline'] else ROOT+'/out/scene.blend'
    env=os.environ.copy();env.update(TMPDIR=TMP,OMP_NUM_THREADS='6',OPENBLAS_NUM_THREADS='1')
    log=open(ROOT+'/out/gallery_'+mode+'_worker_%d.log'%worker,'w')
    cmd=[BLENDER,'-b',scene,'-t','6','-P',ROOT+('/make_scene.py' if final else '/gallery_preview.py'),'--']
    if final:cmd+=['render',folder,','.join(map(str,assigned))]
    else:cmd+=[folder,sys.argv[2] if len(sys.argv)>2 else 'on',','.join(map(str,assigned))]
    jobs.append(subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT))
print('LAUNCHED',mode,len(jobs),'OPTIX workers',started,flush=True)
for job in jobs:
    if job.wait():raise RuntimeError('Render worker failed')
print('FINISHED',mode,round(time.time()-started,2),'seconds',flush=True)
if final:
    manifest=json.load(open(ROOT+'/out/render_manifest.json'));manifest.update(render_finished_epoch=time.time(),render_elapsed_seconds=time.time()-started);json.dump(manifest,open(ROOT+'/out/render_manifest.json','w'),indent=2)
    subprocess.run(['@ARGUS_PYTHON@',ROOT+'/deliver.py'],check=True)
else:
    with open(folder+'/inspection.json','w') as output:subprocess.run(['@ARGUS_PYTHON@',ROOT+'/lookdev_inspect.py',folder,'--out',folder],stdout=output,check=True)
