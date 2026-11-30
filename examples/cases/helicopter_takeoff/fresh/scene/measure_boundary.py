import bpy,json,numpy as np
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parent;s=bpy.context.scene
results={}
for f in [1,240]:
 s.frame_set(f)
 points=[]
 for x in np.linspace(-80,80,2001):
  p=world_to_camera_view(s,s.camera,Vector((x,100,-0.04)))
  if 0<=p.x<=1:points.append([p.x*1280,(1-p.y)*720])
 for y in np.linspace(100,-40,2001):
  p=world_to_camera_view(s,s.camera,Vector((80,y,-0.04)))
  if 0<=p.x<=1 and 0<=p.y<=1:points.append([p.x*1280,(1-p.y)*720])
 results[str(f)]=points
(root/'out/projected_field_boundary.json').write_text(json.dumps(results))
print('PROJECTED BOUNDARY',[(f,points[0],points[-1]) for f,points in results.items()])
