"""Resample genuine Mantaflow combustion grids into world-space shot caches.
Blend advected wavelet detail with base fields to avoid sparkling voxel aliasing.
No analytic flame shapes are introduced; all density/emission remain simulated.
"""
import openvdb as vdb,numpy as np,sys
from pathlib import Path
R=Path(__file__).resolve().parent;dest=R/'out/fire_vdb';dest.mkdir(exist_ok=True)
def blur(a):
 for axis in range(3):a=(np.roll(a,1,axis)+2*a+np.roll(a,-1,axis))*.25
 return a
def up2(a):
 for ax in range(3):
  sh=list(a.shape);sh[ax]*=2;b=np.zeros(sh,dtype=np.float32);lo=[slice(None)]*3;hi=lo.copy();lo[ax]=slice(0,None,2);hi[ax]=slice(1,None,2)
  b[tuple(lo)]=.75*a+.25*np.roll(a,1,ax);b[tuple(hi)]=.75*a+.25*np.roll(a,-1,ax);a=b
 return a
frames=[1,80,160,240] if '--keys' in sys.argv else range(1,241)
for frame in frames:
 src=frame+60;fn=R/f'out/cache/noise/fluid_noise_{src:04d}.vdb';base=R/f'out/cache/data/fluid_data_{src:04d}.vdb';out=[]
 for key in ['flame','density']:
  gn=vdb.read(str(fn),key+'_noise');a=np.zeros((138,138,208),dtype=np.float32);gn.copyToArray(a)
  if key=='flame':
   gb=vdb.read(str(base),key);b=np.zeros((69,69,104),dtype=np.float32);gb.copyToArray(b);a=.72*up2(b)+.28*blur(a)
  else:a=blur(a)
  a[a<.001]=0
  g=vdb.FloatGrid();g.name=key;g.copyFromArray(a);g.gridClass=vdb.GridClass.FOG_VOLUME
  g.transform=vdb.createLinearTransform(matrix=[[3.6/138,0,0,0],[0,3.6/138,0,0],[0,0,5.4/208,0],[-1.8,-1.8,-.1,1]])
  out.append(g)
 vdb.write(str(dest/f'fire_{frame:04d}.vdb'),out)
 if frame%10==0 or '--keys' in sys.argv:print('Processed Mantaflow shot frame',frame,flush=True)
