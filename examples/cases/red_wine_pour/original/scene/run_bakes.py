import subprocess,os
b='@ARGUS_BLENDER@';jobs=[]
for mode,threads in [('main',6),('reservoir',4)]:
 env=os.environ.copy();env['OMP_NUM_THREADS']=str(threads);env['TMPDIR']='@ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0'
 p=subprocess.Popen([b,'-b','-t',str(threads),'-P','prepare_bakes.py','--',mode],env=env,stdout=open('out/repair_bake_'+mode+'.log','w'),stderr=subprocess.STDOUT);jobs.append(p);print(mode,p.pid,flush=True)
for p in jobs:print('DONE',p.pid,p.wait(),flush=True)
