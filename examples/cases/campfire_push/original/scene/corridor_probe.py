import bpy,json
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view as project
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/corridor_base.blend'),load_ui=False);s=bpy.context.scene
right=Vector((.936,.351,0));deep=Vector((-.351,.936,0))
for f in [61,180,300]:
 s.frame_set(f)
 print('FRAME',f)
 for u,v,z in [(1.7,-2.0,.3),(2.2,-2.5,.3),(.9,-1.8,.3),(3,-2,.3),(-2,6,1),(1,6,1),(-1,13,1),(5,14,1),(1,28,1)]:
  p=right*u+deep*v;p.z=z;q=project(s,s.camera,p);print((u,v,z),tuple(round(t,3) for t in q))
m=bpy.data.materials['Smooth blue atmospheric volume']
for n in m.node_tree.nodes:
 print('NODE',n.name,n.type,getattr(n,'operation',''),[(x.name,list(x.default_value) if hasattr(x.default_value,'__len__') and not isinstance(x.default_value,str) else x.default_value) for x in n.inputs if hasattr(x,'default_value') and x.enabled])
