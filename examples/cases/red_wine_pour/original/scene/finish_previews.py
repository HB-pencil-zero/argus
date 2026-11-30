import os,time,subprocess
B='@ARGUS_BLENDER@'
while 'BAKE_MESH_COMPLETE' not in open('out/bake_final.log').read():time.sleep(2)
with open('out/finalize.log','w') as log:
 subprocess.run([B,'-b','-t','4','-P','make_scene.py','--','finalize'],stdout=log,stderr=subprocess.STDOUT,check=True)
print('FINALIZED',flush=True)
jobs=[]
for i,fs in enumerate(['1,80','160,240']):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i);env['OMP_NUM_THREADS']='3'
 log=open(f'out/keyframes_{i}.log','w');p=subprocess.Popen([B,'-b','-t','3','-P','make_scene.py','--','render','--frames',fs,'--folder','preview','--samples','96'],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
for p,l in jobs:
 if p.wait():raise RuntimeError('Keyframe render failed')
 l.close()
print('FOUR_KEYFRAMES_READY',flush=True)
