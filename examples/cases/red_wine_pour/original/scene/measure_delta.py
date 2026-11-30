import bpy,os,json
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
result={}
for label,path in [('base','out/scene_base.blend'),('repair','out/scene.blend')]:
 bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path));s=bpy.context.scene
 for ob in s.objects:
  for md in ob.modifiers:
   if md.type=='FLUID' and md.fluid_type=='DOMAIN':md.show_viewport=False
 cam=s.camera;glass=bpy.data.objects['Bordeaux • hand-blown crystal • 239 mm'];pts=[glass.matrix_world@v.co for v in glass.data.vertices]
 records=[]
 for f in [1,80,160,210,240]:
  s.frame_set(f);bpy.context.view_layer.update();ps=[world_to_camera_view(s,cam,v) for v in pts]
  records.append({'frame':f,'height_pct':100*(max(v.y for v in ps)-min(v.y for v in ps)),'foot_clearance_px':720*min(v.y for v in ps),'lens_mm':cam.data.lens})
 result[label]=records
json.dump(result,open('out/repair_measured_delta.json','w'),indent=2);print(json.dumps(result,indent=2))
