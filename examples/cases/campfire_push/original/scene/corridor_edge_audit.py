import bpy,json
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;s.frame_set(180)
for o in s.objects:
 if o.type=='MESH' and not o.hide_render and max(o.dimensions)>25:
  print(o.name,list(o.location),list(o.dimensions),[m.name if m else '' for m in o.data.materials])
for o in s.objects:
 if o.type=='MESH' and not o.hide_render and any(k in o.name.lower() for k in ['horizon','bank','ground','hill','floor','veil']):print('GROUND',o.name,list(o.dimensions))
print('SETTINGS',s.cycles.volume_step_rate,s.cycles.volume_max_steps)
