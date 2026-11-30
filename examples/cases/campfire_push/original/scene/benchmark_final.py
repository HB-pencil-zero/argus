from pathlib import Path
import subprocess,os,time,json
R=Path(__file__).resolve().parent;env=os.environ.copy();env['TMPDIR']=str(R/'tmp');jobs=[];t=time.monotonic()
for i in [1,80,120,160,240]:
 p=R/f'out/fire_refined/fire_{i:04d}.vdb'
 while not p.exists():time.sleep(2)
 log=open(R/f'out/logs/key_{i}.log','w')
 proc=subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','4','-P','make_scene.py','--','--stage','key','--start',str(i),'--end',str(i)],env=env,cwd=R,stdout=log,stderr=subprocess.STDOUT);jobs.append((proc,log))
for p,l in jobs:p.wait();l.close();assert p.returncode==0
print('BENCHMARK WALL',time.monotonic()-t,flush=True)
