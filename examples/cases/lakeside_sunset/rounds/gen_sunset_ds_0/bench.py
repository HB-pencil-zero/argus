import bpy, time, sys, os
sc=bpy.context.scene
sc.render.resolution_x,sc.render.resolution_y=640,360
sc.cycles.samples=int(os.environ.get('S','32'))
sc.render.use_overwrite=True; sc.render.use_placeholder=False
sc.frame_set(1)
sc.render.filepath=os.environ['OUTP']
t=time.time(); bpy.ops.render.render(write_still=True); print('T',time.time()-t)
