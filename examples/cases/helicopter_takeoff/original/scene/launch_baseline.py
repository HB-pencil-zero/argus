import subprocess,os,time
from pathlib import Path
root=Path(__file__).resolve().parent
while not (root/'out/f2_bake.log').read_text().rstrip().endswith('Blender quit'):time.sleep(2)
ps=[]
for i,v in enumerate(['original','gloss','open']):
 env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(i);env['TMPDIR']='@ARGUS_TMP@/argus_v64_helicopter_r1_m2'
 log=open(root/f'out/f2_diagnostic_{v}.log','w')
 ps.append(subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','8','--python-exit-code','1','-P',str(root/'aircraft_diagnostic.py'),'--',v],env=env,stdout=log,stderr=subprocess.STDOUT))
for p in ps:p.wait()
