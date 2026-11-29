import subprocess, os, time, json
root=os.path.dirname(os.path.abspath(__file__))
blender='@ARGUS_BLENDER@'
env=os.environ.copy();env['TMPDIR']='@ARGUS_TMP@/argus_v64_vase_shatter_r0_g2_g0';env['OMP_NUM_THREADS']='6'
started=time.time()
jobs=[]
for mode in ['original','neutral','no_bump']:
 jobs.append(subprocess.Popen([blender,'-b',root+'/out/scene.blend','-t','6','-P',root+'/floor_diagnostic.py','--',mode],env=env,stdout=open(root+'/out/floor_diagnostic_'+mode+'.log','w'),stderr=subprocess.STDOUT))
for job in jobs:
 if job.wait():raise RuntimeError('Diagnostic failed')
for mode in ['original','neutral','no_bump']:
 result=subprocess.check_output(['@ARGUS_PYTHON@',root+'/lookdev_inspect.py',root+'/out/preview/diagnostic/'+mode,'--out',root+'/out/preview/diagnostic/'+mode],text=True)
 open(root+'/out/preview/diagnostic/'+mode+'/inspection.json','w').write(result)
print('Diagnostic complete in',round(time.time()-started,1),'seconds',flush=True)
