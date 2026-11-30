import openvdb as v
print('read',v.read.__doc__)
g=v.read('out/cache/noise/fluid_noise_0061.vdb','flame_noise')
print('bbox',g.evalActiveVoxelBoundingBox());print('transform',g.transform);print('methods',[x for x in dir(g.transform) if not x.startswith('_')]);print('arraycopy',g.copyToArray.__doc__);print('newtransform',v.createLinearTransform.__doc__)
print('metadata',g.metadata)
