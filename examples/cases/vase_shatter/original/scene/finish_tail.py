import subprocess,os
blender='@ARGUS_BLENDER@'
root=os.path.dirname(os.path.abspath(__file__))
subprocess.run([blender,'-b','out/scene.blend','-t','6','-P','volume_delivery.py'],check=True,stdout=open('out/tail_scene.log','w'),stderr=subprocess.STDOUT)
jobs=[]
for worker in range(6):
 frames=list(range(175+worker,186,6))
 span=[','.join(map(str,frames))] if len(frames)>1 else [str(frames[0]),str(frames[0])]
 jobs.append(subprocess.Popen([blender,'-b','out/scene.blend','-t','6','-P','make_scene.py','--','render','out/frames']+span,stdout=open('out/tail_worker_%d.log'%worker,'w'),stderr=subprocess.STDOUT))
for job in jobs:
 if job.wait():raise RuntimeError('Tail renderer failed')
subprocess.run(['@ARGUS_PYTHON@','deliver.py'],check=True)
