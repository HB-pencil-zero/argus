from pathlib import Path
import re
p=Path('make_scene.py');s=p.read_text();s=s.split("# --- Final look development")[0] if "# --- Final look development" in s else s[:s.index("if __name__=='__main__':")]
r=Path('refine_scene.py').read_text();r=r[r.index('def refine('):r.index("if __name__=='__main__':")].replace('m.aim(', 'aim(')
e=Path('embellish.py').read_text();e=e[e.index('def polish_set('):e.index("if __name__=='__main__':")].replace('m.mat_principled(', 'mat_principled(').replace('m.lathe(', 'lathe(').replace('m.area(', 'area(')
d=Path('decanter_sim.py').read_text();d=d[d.index('bpy.ops.wm.open_mainfile'):];d=re.sub(r'\bm\.', '', d);d='def reservoir_bake():\n'+''.join(' '+line+'\n' for line in d.splitlines())
f=Path('finalize_scene.py').read_text();f=f[f.index('bpy.ops.wm.open_mainfile'):];f=re.sub(r'\bm\.', '', f);f='def finalize():\n'+''.join(' '+line+'\n' for line in f.splitlines())
# The complete delivery orchestration is embedded here, not dependent on helper scripts.
renderall=Path('render_all.py').read_text();renderall=renderall[renderall.index('ROOT=os.path.dirname'):];renderall=renderall.replace("['ffmpeg','-y'","['ffmpeg','-y'")
rfunc='def deliver():\n import subprocess,time\n'+''.join(' '+line+'\n' for line in renderall.splitlines())
verify=Path('verify_delivery.py').read_text();verify=verify[verify.index('fs='):]
vfunc='def verify():\n import subprocess,cv2,numpy as np\n'+''.join(' '+line+'\n' for line in verify.splitlines())
s+='\n# --- Final look development, reservoir bake, scene assembly and delivery ---\n'+r+'\n'+e+'\n'+d+'\n'+f+'\n'+rfunc+'\n'+vfunc
s+='''
def pipeline(res=144):
 """Rebuild, bake both FLIP domains, inspect keyframes, render and encode all 240 frames."""
 import subprocess
 blender=bpy.app.binary_path
 def command(mode,threads=4,extra=None):
  return [blender,'-b','-t',str(threads),'-P',os.path.abspath(__file__),'--',mode]+(extra or [])
 build(res)
 logs=[];jobs=[]
 for mode,threads in [('bake',6),('reservoir',4)]:
  fp=open(os.path.join(OUT,mode+'_pipeline.log'),'w');logs.append(fp)
  env=os.environ.copy();env['OMP_NUM_THREADS']=str(threads);env['TMPDIR']=CACHE
  jobs.append(subprocess.Popen(command(mode,threads),env=env,stdout=fp,stderr=subprocess.STDOUT))
 for job in jobs:
  if job.wait():raise RuntimeError('Mantaflow bake failed')
 for fp in logs:fp.close()
 finalize()
 render([1,80,160,240],'preview',96)
 subprocess.run(['@ARGUS_PYTHON@',os.path.join(ROOT,'lookdev_inspect.py'),os.path.join(OUT,'preview'),'--out',os.path.join(OUT,'preview')],check=True)
 deliver()
 subprocess.run(['@ARGUS_PYTHON@',os.path.join(ROOT,'lookdev_inspect.py'),os.path.join(OUT,'frames'),'--out',os.path.join(OUT,'preview')],check=True)
 verify()

if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['build']
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('mode',choices=['build','bake','reservoir','finalize','render','deliver','verify','pipeline'])
 p.add_argument('--res',type=int,default=144)
 p.add_argument('--frames',default='1,80,160,240')
 p.add_argument('--folder',default='preview')
 p.add_argument('--samples',type=int,default=96)
 a=p.parse_args(args)
 if a.mode=='build':build(a.res)
 elif a.mode=='bake':bake()
 elif a.mode=='reservoir':reservoir_bake()
 elif a.mode=='finalize':finalize()
 elif a.mode=='deliver':deliver()
 elif a.mode=='verify':verify()
 elif a.mode=='pipeline':pipeline(a.res)
 else:
  fs=list(range(int(a.frames.split(':')[0]),int(a.frames.split(':')[1])+1)) if ':' in a.frames else [int(v) for v in a.frames.split(',')]
  render(fs,a.folder,a.samples)
'''
p.write_text(s)
compile(s,'make_scene.py','exec')
print('Consolidated',len(s),'bytes')
