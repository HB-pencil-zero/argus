import openvdb as v,numpy as np
for path,key,shape in [('out/cache/data/fluid_data_0061.vdb','flame',(69,69,104)),('out/cache/noise/fluid_noise_0061.vdb','flame_noise',(138,138,208)),('out/fire_vdb/fire_0001.vdb','flame',(138,138,208))]:
 g=v.read(path,key);a=np.zeros(shape,np.float32);g.copyToArray(a)
 coords=np.indices(shape);com=[float((a*c).sum()/a.sum()) for c in coords];print(path,'COM index',com,'world',g.transform.indexToWorld(com),'max',a.max(),'bounds',g.evalActiveVoxelBoundingBox())
 print('PEAK',np.unravel_index(a.argmax(),a.shape))
