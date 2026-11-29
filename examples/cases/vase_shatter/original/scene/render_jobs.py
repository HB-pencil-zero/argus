import subprocess,os,time,argparse
p=argparse.ArgumentParser();p.add_argument('--preview',action='store_true');p.add_argument('--workers',type=int,default=4);a=p.parse_args()
root=os.path.dirname(os.path.abspath(__file__))
blender='@ARGUS_BLENDER@'
folder='out/preview' if a.preview else 'out/frames'
jobs=[]
for i in range(a.workers):
 if a.preview:
  fs=[1,80,159,240][i::a.workers]
  if not fs:continue
  span=[','.join(map(str,fs))] if len(fs)>1 else [str(fs[0]),str(fs[0])]
 else:
  start=1+i*240//a.workers;end=(i+1)*240//a.workers;span=[str(start),str(end)]
 log=open(root+'/out/'+('preview' if a.preview else 'render')+'_worker_%d.log'%i,'w')
 env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m1';env['OMP_NUM_THREADS']='6'
 cmd=[blender,'-b',root+'/out/scene.blend','-P',root+'/make_scene.py','--','render',folder]+span
 jobs.append(subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env))
print('Launched',len(jobs),'OPTIX workers; GPU assignment',os.environ.get('CUDA_VISIBLE_DEVICES'),flush=True)
for j in jobs:
 j.wait()
 if j.returncode:raise RuntimeError('Blender worker failed: '+str(j.returncode))
print('All render workers finished',flush=True)
