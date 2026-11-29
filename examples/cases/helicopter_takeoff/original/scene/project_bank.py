import bpy,json
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
bpy.ops.wm.open_mainfile(filepath='out/lighting_base.blend');s=bpy.context.scene
for f in [1,160,240]:
 s.frame_set(f)
 print('FRAME',f,'lens',s.camera.data.lens)
 for x,y in [(-5.4,-7.4),(-6,-6),(-5,-5.5),(-4.7,-8.4)]:
  print(x,y,[(round(p.x,3),round(p.y,3)) for p in [world_to_camera_view(s,s.camera,Vector((x,y,z))) for z in [0,1.5,2.0]]])
