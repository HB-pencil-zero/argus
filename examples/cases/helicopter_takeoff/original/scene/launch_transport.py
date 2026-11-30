import subprocess,os
from pathlib import Path
ps=[]
for i,f in enumerate([80,120,180]):
 e=os.environ.copy();e['CUDA_VISIBLE_DEVICES']=str(i);e['TMPDIR']='@ARGUS_TMP@/argus_v64_helicopter_r0_g0_g2'
 log=open(f'out/transport_{f}.log','w');ps.append(subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','6','-P','transport_diagnostic.py','--',str(f)],env=e,stdout=log,stderr=subprocess.STDOUT))
for p in ps:print(p.wait(),flush=True)
