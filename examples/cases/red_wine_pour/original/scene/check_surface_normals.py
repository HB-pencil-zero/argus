import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;s.frame_set(160)
for n in ['WINE • MANTAFLOW LIQUID DOMAIN','DECANTER WINE • MANTAFLOW RESERVOIR']:
 ob=bpy.data.objects[n];ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh();print(n,len(me.polygons),sum(p.use_smooth for p in me.polygons));ev.to_mesh_clear()
