import openvdb as v,numpy as np
for fr in [1,10,30,61,140,220,300]:
 g=v.read(f'out/cache/data/fluid_data_{fr:04d}.vdb','flame');shape=g.metadata['file_base_resolution'];a=np.zeros(shape,np.float32);g.copyToArray(a);ix=np.indices(shape);com=[float((a*c).sum()/a.sum()) for c in ix];print(fr,'shape',shape,'COM',com,'bounds',g.evalActiveVoxelBoundingBox(),'max',a.max())
