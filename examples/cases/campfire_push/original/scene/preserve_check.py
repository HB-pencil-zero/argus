import bpy,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
out=[]
for name in ['composition_base.blend','scene.blend']:
 bpy.ops.wm.open_mainfile(filepath=str(R/'out'/name));s=bpy.context.scene
 r={'file':name,'protected_objects':{},'light_curves':{},'fire_materials':{},'samples':s.cycles.samples,'view':[s.view_settings.view_transform,s.view_settings.look]}
 for o in s.objects:
  if o.type in ['VOLUME','LIGHT'] or o.name.startswith(('Charred scanned pine log','Fire ring moss stone','Drifting ember')):
   s.frame_set(180);r['protected_objects'][o.name]={'loc':list(o.location),'scale':list(o.scale),'rot':list(o.rotation_euler)}
   if o.type=='LIGHT':
    r['protected_objects'][o.name].update(color=list(o.data.color),energy=o.data.energy)
    if o.data.animation_data:
     r['light_curves'][o.name]=[[fc.data_path,[[float(k.co.x),float(k.co.y)] for k in fc.keyframe_points]] for fc in o.data.animation_data.action.fcurves]
 out.append(r)
assert out[0]['protected_objects']==out[1]['protected_objects']
assert out[0]['light_curves']==out[1]['light_curves']
assert out[0]['view']==out[1]['view']
(R/'out/preservation_validation.json').write_text(json.dumps({'protected_objects':len(out[0]['protected_objects']),'lights_and_curves_unchanged':True,'world_position_scale_rotation_unchanged':True,'AgX_unchanged':True},indent=2))
print('PRESERVATION PASS',len(out[0]['protected_objects']))
