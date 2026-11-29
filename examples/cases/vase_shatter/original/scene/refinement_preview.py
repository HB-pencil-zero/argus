import os,sys,subprocess,shutil
from pathlib import Path
stage=int(sys.argv[1]);blender='@ARGUS_BLENDER@'
subprocess.run([blender,'-b','out/scene.blend','-t','6','-P','make_scene.py','--','cinema',str(stage)],check=True,stdout=open('out/refine_%d.log'%stage,'w'),stderr=subprocess.STDOUT)
subprocess.run(['@ARGUS_PYTHON@','render_jobs.py','--preview','--workers','4'],check=True)
for name in ['lookdev_4k_grid.jpg','lookdev_crop_1to1.jpg']:Path('out/preview',name).unlink(missing_ok=True)
with open('out/preview/iteration_%d.json'%(stage-2),'w') as handle:subprocess.run(['@ARGUS_PYTHON@','lookdev_inspect.py','out/preview','--out','out/preview'],stdout=handle,check=True)
folder=Path('out/preview/iteration_%d'%(stage-2));folder.mkdir(exist_ok=True)
for name in ['0001.png','0080.png','0159.png','0240.png','lookdev_4k_grid.jpg','lookdev_crop_1to1.jpg']:shutil.copy2(Path('out/preview',name),folder/name)
