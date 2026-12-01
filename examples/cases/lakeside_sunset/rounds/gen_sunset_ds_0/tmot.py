import bpy, time
sc=bpy.context.scene
sc.render.resolution_x,sc.render.resolution_y=480,270
sc.cycles.samples=8
sc.render.use_overwrite=True; sc.render.use_placeholder=False
for f in (1,120,240):
    sc.frame_set(f)
    sc.render.filepath='__ROUND_DIR__/tmp/mot_%03d.png'%f
    t=time.time(); bpy.ops.render.render(write_still=True); print('TM',f,round(time.time()-t,2))
