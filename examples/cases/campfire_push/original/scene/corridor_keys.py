from pathlib import Path
import subprocess,sys,os,time
R=Path(__file__).resolve().parent;folder=sys.argv[1];jobs=[]
for i in [1,80,120,160,240]:
 (R/'out'/folder).mkdir(exist_ok=True,parents=True)
 log=open(R/f'out/logs/corridor_{folder.replace("/","_")}_{i}.log','w')
 p=subprocess.Popen(['@ARGUS_BLENDER@','-b','-t','3','--python-exit-code','1','-P',str(R/'floor_render.py'),'--',folder,str(i)],stdout=log,stderr=subprocess.STDOUT);jobs.append((p,log))
for p,l in jobs:p.wait();l.close();assert p.returncode==0
print('KEYS COMPLETE',folder,flush=True)
