import openvdb as v,json,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import collision_pipeline as C
files=sorted((C.CACHE/'raw/data').glob('*.vdb'));p=files[-2]
print('PROBE',p.name,flush=True)
for g in v.readAllGridMetadata(str(p)):
 print(g.name,g.metadata,g.transform.info(),flush=True)
g=v.read(str(p),'flame');print('FLAME',g.evalActiveVoxelBoundingBox(),g.activeVoxelCount(),flush=True)
