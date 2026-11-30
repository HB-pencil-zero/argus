import bpy,bmesh,os,sys,json
from mathutils import Vector
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;r=[]
for frame in [1,80,160,180,200,240]:
 s.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get()
 for name in ['WINE • MANTAFLOW LIQUID DOMAIN','DECANTER WINE • MANTAFLOW RESERVOIR']:
  ob=bpy.data.objects[name];ev=ob.evaluated_get(dg);me=ev.to_mesh();pts=[ev.matrix_world@v.co for v in me.vertices]
  bm=bmesh.new();bm.from_mesh(me);vol=abs(bm.calc_volume(signed=True))*abs(ev.matrix_world.determinant());bm.free()
  r.append({'frame':frame,'object':name,'vertices':len(me.vertices),'faces':len(me.polygons),'volume_ml':vol*1e6,'min_xyz':[min(v[k] for v in pts) for k in range(3)] if pts else None,'max_xyz':[max(v[k] for v in pts) for k in range(3)] if pts else None});ev.to_mesh_clear()
json.dump(r,open('out/fluid_geometry_audit.json','w'),indent=2);print(json.dumps(r,indent=2))
