import bpy
for file in ['noise/fluid_noise_0021.vdb','noise/fluid_noise_0061.vdb','noise/fluid_noise_0140.vdb','data/fluid_data_0061.vdb']:
 v=bpy.data.volumes.new(file);v.filepath='//out/cache/'+file;v.grids.load();print('FILE',file,'err',v.grids.error_message)
 for g in v.grids:print(g.name,[tuple(row) for row in g.matrix_object])
