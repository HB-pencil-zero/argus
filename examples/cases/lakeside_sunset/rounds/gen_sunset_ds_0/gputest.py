import bpy
sc=bpy.context.scene
sc.render.engine='CYCLES'
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='CUDA'
prefs.get_devices()
for d in prefs.devices: print('DEV',d.name,d.type,d.use)
for i,d in enumerate(prefs.devices):
    d.use = (d.type=='CUDA')
sc.cycles.device='GPU'
sc.cycles.samples=64
sc.render.resolution_x=640; sc.render.resolution_y=360
sc.render.filepath='__ROUND_DIR__/tmp/gt.png'
bpy.ops.mesh.primitive_monkey_add()
import time; t=time.time()
bpy.ops.render.render(write_still=True)
print('RENDER_TIME', time.time()-t)
