import openvdb as v,numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent
for i in [1,20,40]:
 p=R/f'out/fire_f3/fire_{i:04d}.vdb'
 if not p.exists():continue
 g=v.read(str(p),'flame');r=g.metadata['file_base_resolution'];a=np.zeros(r,np.float32);g.copyToArray(a)
 np.save(R/f'out/f3_audit/flame_{i:04d}.npy',a.max(axis=1).T[::-1])
 print(i,'res',r,'max',a.max(),'mass',a.sum(),flush=True)
