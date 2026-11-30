import bpy,json,os
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False)
s=bpy.context.scene
# Relocate only task-local references without opening any former attempt.
for v in bpy.data.volumes:
 v.filepath=str(R/'out/fire_refined'/Path(v.filepath).name)
for o in s.objects:
 for m in o.modifiers:
  if m.type=='FLUID' and m.fluid_type=='DOMAIN':m.domain_settings.cache_directory=str(R/'tmp/cache_refined')
s.frame_set(61);bpy.context.view_layer.update()
result={'camera':{},'objects':[],'images':[],'collections':[c.name for c in bpy.data.collections]}
for f in [61,120,180,240,300]:
 s.frame_set(f);bpy.context.view_layer.update();cam=s.camera
 result['camera'][str(f)]={'loc':list(cam.location),'rot':list(cam.rotation_euler),'lens':cam.data.lens}
for o in s.objects:
 if any(x in o.name for x in ['tree','Tree','stump','Fire ring','focus','floor','mist','Mantaflow']):
  result['objects'].append({'name':o.name,'loc':list(o.location),'dim':list(o.dimensions),'scale':list(o.scale),'data':o.data.name if o.data else '', 'verts':len(o.data.vertices) if o.type=='MESH' else 0})
for im in bpy.data.images:
 if im.source=='FILE':result['images'].append({'name':im.name,'path':im.filepath,'size':list(im.size)})
(R/'out/composition_before_audit.json').write_text(json.dumps(result,indent=2))
print('CAMERA',result['camera'])
for o in result['objects']:
 if not o['name'].startswith('Deep'):print(o)
print('VOLUMES',[(v.name,v.filepath) for v in bpy.data.volumes])
print('LIGHTS',[(o.name,list(o.location),o.data.energy) for o in s.objects if o.type=='LIGHT'])
print('FOCUS',s.camera.data.dof.focus_object.name)
print('ASSET_IMAGES',len(result['images']), 'OBJECTS',len(s.objects))
bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/composition_base.blend'))
