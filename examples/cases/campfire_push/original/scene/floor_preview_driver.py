import subprocess,os,time,sys,json
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';BL='@ARGUS_BLENDER@';v=sys.argv[1];keys=[1,80,160,240] if len(sys.argv)<3 else [int(x) for x in sys.argv[2].split(',')];env=os.environ.copy();env['TMPDIR']=str(R/'tmp');jobs=[];start=time.monotonic()
for i in keys:
 log=open(O/f'logs/floor_{v}_{i}.log','w');p=subprocess.Popen([BL,'-b','-t','3','--python-exit-code','1','-P',str(R/'floor_render.py'),'--',f'preview/{v}',str(i)],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
while any(p.poll() is None for p,l in jobs):time.sleep(2)
for p,l in jobs:l.close();assert p.returncode==0,p.returncode
print('PREVIEW_SECONDS',time.monotonic()-start)
