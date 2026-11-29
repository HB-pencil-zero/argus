from pathlib import Path
import os,subprocess,sys,time,json
R=Path(__file__).resolve().parent;O=R/'out';env=os.environ.copy();env['TMPDIR']=str(R/'tmp')
iteration=sys.argv[1];jobs=[];t=time.monotonic()
for k,i in enumerate([1,80,160,240]):
 log=open(O/f'logs/f3_preview_{iteration}_{i}.log','w');p=subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','3','-P',str(R/'f3_preview.py'),'--',iteration,str(i)],env=env,stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
for p,l in jobs:p.wait();l.close();assert p.returncode==0,p.returncode
result=subprocess.check_output(['@ARGUS_PYTHON@',str(R/'lookdev_inspect.py'),str(O/'preview'/iteration),'--out',str(O/'preview'/iteration)],text=True)
(O/'preview'/f'{iteration}_metrics.json').write_text(result);print(result);print('KEYS_SECONDS',time.monotonic()-t)
