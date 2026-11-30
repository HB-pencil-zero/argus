import openvdb as vdb,numpy as np,sys
from pathlib import Path
R=Path(__file__).resolve().parent;dest=R/'out/fire_stable';dest.mkdir(exist_ok=True)
if '--first' in sys.argv:frames=[1]
elif '--keys' in sys.argv:frames=[1,80,160,240]
else:frames=range(1,241)
for frame in frames:
 src=R/f'out/cache_stable/data/fluid_data_{frame+60:04d}.vdb';out=[]
 for key in ['flame','density']:
  g=vdb.read(str(src),key);res=g.metadata['file_base_resolution'];g.transform=vdb.createLinearTransform(matrix=[[2.8/res[0],0,0,0],[0,2.8/res[1],0,0],[0,0,4.4/res[2],0],[-1.4,-1.4,-.1,1]])
  if key=='flame' and (frame%20==0 or frame==1):
   a=np.zeros(res,np.float32);g.copyToArray(a);coords=np.indices(res);com=[float((a*c).sum()/a.sum()) for c in coords];print('Physical flame COM',frame,g.transform.indexToWorld(com),'resolution',res,flush=True)
  out.append(g)
 vdb.write(str(dest/f'fire_{frame:04d}.vdb'),out)
 if frame%10==0 or '--keys' in sys.argv:print('Shot cache',frame,flush=True)
