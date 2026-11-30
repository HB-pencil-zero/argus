import os,subprocess
jobs=[]
for i,(lo,hi) in enumerate([(130,155),(156,180),(181,210),(211,240)],2):
 log=open('out/render_late_%d.log'%i,'w');env=os.environ.copy();env['OMP_NUM_THREADS']='6'
 p=subprocess.Popen(['@ARGUS_BLENDER@','-b','out/scene.blend','-P','make_scene.py','--','render','out/frames',str(lo),str(hi)],stdout=log,stderr=subprocess.STDOUT,env=env)
 jobs.append(p);print('OPTIX worker',p.pid,lo,hi,flush=True)
for p in jobs:
 p.wait()
 if p.returncode:raise RuntimeError('Worker failed')
print('Late render complete',flush=True)
