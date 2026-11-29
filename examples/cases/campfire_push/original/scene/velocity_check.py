import openvdb as v,numpy as np,bpy
for fr in [1,10,30,61]:
 f=v.read(f'out/cache_final/data/fluid_data_{fr:04d}.vdb','flame');sh=f.metadata['file_base_resolution'];a=np.zeros(sh,np.float32);f.copyToArray(a)
 g=v.read(f'out/cache_final/data/fluid_data_{fr:04d}.vdb','velocity');vel=np.zeros((*sh,3),np.float32);g.copyToArray(vel)
 print(fr,'velmean',[(a*vel[:,:,:,i]).sum()/a.sum() for i in range(3)],'velmax',abs(vel).max(),flush=True)
bpy.ops.wm.open_mainfile(filepath='out/simulation_final.blend');d=bpy.data.objects['Mantaflow Fire Smoke Domain'].modifiers[0].domain_settings
for k in ['alpha','beta','vorticity','flame_vorticity']:print(k,getattr(d,k),d.bl_rna.properties[k].description)
print('gravity',bpy.context.scene.gravity[:])
