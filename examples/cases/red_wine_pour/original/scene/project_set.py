import bpy,os
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=os.path.abspath('out/scene.blend'));s=bpy.context.scene;s.frame_set(1)
for ob in s.objects:
 if ob.name.startswith(('CELLAR • warm practical','CELLAR • recessed','CELLAR • deep','CELLAR • rack upright')):
  p=world_to_camera_view(s,s.camera,ob.location);print(ob.name,list(ob.location),[round(v,3) for v in p])
