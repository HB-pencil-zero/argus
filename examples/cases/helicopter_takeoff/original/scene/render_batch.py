import os,sys,subprocess,time,json
from pathlib import Path
root=Path(__file__).resolve().parent
folder=sys.argv[1];stage=sys.argv[2];items=sys.argv[3:]
Path(folder).mkdir(parents=True,exist_ok=True)
children=[];start=time.monotonic()
gpu_ids=os.environ.get('RENDER_GPUS','0,1,2,3').split(',')
for i,item in enumerate(items):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=gpu_ids[i%len(gpu_ids)];env['TMPDIR']='@ARGUS_TMP@/argus_v64_helicopter_r1_m2'
 log=open(Path(folder)/(item+'.log'),'w')
 cmd=['@ARGUS_BLENDER@','-b','-t','8','--python-exit-code','1','-P',str(root/'make_scene.py'),'--',stage,'--folder',folder,'--samples',os.environ.get('RENDER_SAMPLES','48'),'--variant' if stage=='diagnostic' else '--frames',item]
 children.append((item,subprocess.Popen(cmd,env=env,stdout=log,stderr=subprocess.STDOUT)));log.close()
results=[]
for item,p in children:results.append({'item':item,'exit':p.wait()})
Path(folder,'batch.json').write_text(json.dumps({'seconds':time.monotonic()-start,'gpu_visibility':os.environ.get('CUDA_VISIBLE_DEVICES'),'worker_gpu_assignments':[gpu_ids[i%len(gpu_ids)] for i in range(len(items))],'samples':int(os.environ.get('RENDER_SAMPLES','48')),'results':results},indent=2))
print(results,flush=True)
if any(r['exit'] for r in results):sys.exit(1)
