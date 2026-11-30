import os, time, subprocess
root=os.path.dirname(os.path.abspath(__file__))
log=root+'/out/repair_finish.log'
start=time.monotonic()
while True:
 text=open(log).read()
 if 'Traceback' in text:raise RuntimeError(text[-2500:])
 if 'Blender quit' in text:break
 if time.monotonic()-start>800:raise RuntimeError('Build wait deadline')
 time.sleep(2)
subprocess.run(['@ARGUS_PYTHON@',root+'/render_jobs.py','--preview','--workers','4'],check=True)

import shutil,json
for name in ['lookdev_4k_grid.jpg','lookdev_crop_1to1.jpg']:
 path=root+'/out/preview/'+name
 if os.path.exists(path):os.remove(path)
with open(root+'/out/preview/iteration_0.json','w') as handle:
 subprocess.run(['@ARGUS_PYTHON@',root+'/lookdev_inspect.py',root+'/out/preview','--out',root+'/out/preview'],stdout=handle,check=True)
folder=root+'/out/preview/iteration_0';os.makedirs(folder,exist_ok=True)
for name in ['0001.png','0080.png','0159.png','0240.png','lookdev_4k_grid.jpg','lookdev_crop_1to1.jpg']:
 shutil.copy2(root+'/out/preview/'+name,folder+'/'+name)
