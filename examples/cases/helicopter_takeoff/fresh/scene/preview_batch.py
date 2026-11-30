import subprocess,os
from pathlib import Path
root=Path(__file__).resolve().parent
workers=[]
for gpu,frame in enumerate([1,72,168,240]):
    env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(gpu)
    log=open(root/f'out/preview_stage{os.environ.get("ARGUS_BOTANICAL_STAGE","0")}_{frame}.log','w')
    workers.append((subprocess.Popen(['@ARGUS_BLENDER@','-b',str(root/'out/scene.blend'),'-t','6','-P',str(root/'make_scene.py'),'--','--preview',str(frame)],env=env,stdout=log,stderr=subprocess.STDOUT),log))
for worker,log in workers:
    if worker.wait():raise RuntimeError('preview worker failed')
    log.close()
for name in ['lookdev_4k_grid.jpg','lookdev_crop_1to1.jpg']:
    (root/'out/preview'/name).unlink(missing_ok=True)
subprocess.run(['@ARGUS_PYTHON@',str(root/'lookdev_inspect.py'),str(root/'out/preview'),'--out',str(root/'out/preview')],check=True)
