import openvdb as v,numpy as np
for fr in [1,10,30,61,140,220]:
 g=v.read(f'out/cache_final/data/fluid_data_{fr:04d}.vdb','flame');sh=g.metadata['file_base_resolution'];a=np.zeros(sh,np.float32);g.copyToArray(a);ids=np.indices(sh);co=[float((a*c).sum()/a.sum()) for c in ids];print(fr,sh,co,g.evalActiveVoxelBoundingBox(),flush=True)
