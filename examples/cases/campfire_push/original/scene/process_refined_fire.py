import openvdb as v,numpy as np,json,sys,time
from pathlib import Path
R=Path(__file__).resolve().parent;dest=R/'out/fire_refined';dest.mkdir(exist_ok=True)
frames=[1] if '--first' in sys.argv else range(1,241)
report=[]
for i in frames:
 src=R/f'tmp/cache_refined/data/fluid_data_{i+60:04d}.vdb';out=[]
 while not src.exists():time.sleep(2)
 time.sleep(.05)
 for key in ['flame','density']:
  g=v.read(str(src),key);res=g.metadata['file_base_resolution'];g.transform=v.createLinearTransform(matrix=[[2.8/res[0],0,0,0],[0,2.8/res[1],0,0],[0,0,4.4/res[2],0],[-1.4,-1.4,-.1,1]])
  if key=='flame':
   a=np.zeros(res,np.float32);g.copyToArray(a);co=np.indices(res);com=[float((a*c).sum()/a.sum()) for c in co];report.append([i,g.transform.indexToWorld(com),g.evalActiveVoxelBoundingBox()])
  out.append(g)
 v.write(str(dest/f'fire_{i:04d}.vdb'),out)
 if i%20==0:print('CONVERTED',i,flush=True)
(R/'out/refined_cache_report.json').write_text(json.dumps(report,indent=2))
