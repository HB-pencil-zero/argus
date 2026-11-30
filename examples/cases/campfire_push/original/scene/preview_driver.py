from pathlib import Path
import subprocess,os,time
R=Path(__file__).resolve().parent;env=os.environ.copy();env['TMPDIR']=str(R/'tmp')
procs=[]
for f in [1,80,160,240]:
 log=open(R/f'out/logs/preview_{f}.log','w');p=subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','4','-P',str(R/'make_scene.py'),'--','--stage','key','--start',str(f)],env=env,stdout=log,stderr=subprocess.STDOUT);procs.append((p,log))
for p,l in procs:p.wait();l.close();assert p.returncode==0
print('PREVIEW COMPLETE',flush=True)
