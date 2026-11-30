import subprocess,os,time,json
b='@ARGUS_BLENDER@';jobs=[]
for i,frames in enumerate(['1,80,160','210,240']):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i);env['TMPDIR']='@ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0';env['OMP_NUM_THREADS']='3'
 log=open('out/final_diagnostics_'+str(i)+'.log','w');p=subprocess.Popen([b,'-b','-t','3','-P','make_scene.py','--','render','--frames',frames,'--folder','preview','--samples','96'],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
for p,l in jobs:
 assert p.wait()==0
 l.close()
subprocess.run(['@ARGUS_PYTHON@','lookdev_inspect.py','out/preview','--out','out/preview'],check=True,stdout=open('out/preview/final_keyframe_metrics.json','w'))
