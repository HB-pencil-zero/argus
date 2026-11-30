import os,sys,subprocess,time,json
ROOT=os.path.dirname(os.path.abspath(__file__))
BLENDER='@ARGUS_BLENDER@'
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m1'
mode=sys.argv[1]
folder='out/frames' if mode=='final' else 'out/preview/'+mode
os.makedirs(ROOT+'/'+folder,exist_ok=True)
started=time.time()
workers=6 if mode=='final' else 4
frames=list(range(1,241)) if mode=='final' else [int(x) for x in (sys.argv[3] if len(sys.argv)>3 else '1,80,159,240').split(',')]
if mode=='final':json.dump({'start_epoch':started,'samples':48,'workers':workers,'device':'OPTIX','gpu':os.environ.get('CUDA_VISIBLE_DEVICES'),'camera_repair_revision':3,'frames':frames},open(ROOT+'/out/render_manifest.json','w'),indent=2)
jobs=[]
for worker in range(workers):
    assigned=frames[worker::workers]
    if not assigned:continue
    env=os.environ.copy();env.update(TMPDIR=TMP,OMP_NUM_THREADS='6',OPENBLAS_NUM_THREADS='1')
    log=open(ROOT+'/out/camera_'+mode+'_worker_%d.log'%worker,'w')
    if mode=='final':
        span=[','.join(map(str,assigned))] if len(assigned)>1 else [str(assigned[0]),str(assigned[0])]
        cmd=[BLENDER,'-b',ROOT+'/out/scene.blend','-t','6','-P',ROOT+'/make_scene.py','--','render',folder]+span
    else:
        scene=TMP+'/baseline.blend' if mode=='baseline_dof_off' else ROOT+'/out/scene.blend'
        cmd=[BLENDER,'-b',scene,'-t','6','-P',ROOT+'/camera_preview.py','--',folder,sys.argv[2] if len(sys.argv)>2 else 'on',','.join(map(str,assigned))]
    jobs.append(subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT))
print('Launched',mode,len(jobs),'OPTIX workers',flush=True)
for job in jobs:
    if job.wait():raise RuntimeError('Render worker failed')
print('Finished',mode,round(time.time()-started,2),'seconds',flush=True)
if mode=='final':
    manifest=json.load(open(ROOT+'/out/render_manifest.json'));manifest.update(render_finished_epoch=time.time(),render_elapsed_seconds=time.time()-started)
    json.dump(manifest,open(ROOT+'/out/render_manifest.json','w'),indent=2)
    subprocess.run(['@ARGUS_PYTHON@',ROOT+'/deliver.py'],check=True)
else:
    report=subprocess.check_output(['@ARGUS_PYTHON@',ROOT+'/lookdev_inspect.py',folder,'--out',folder],text=True)
    open(folder+'/inspection.json','w').write(report)
    print(report,flush=True)
