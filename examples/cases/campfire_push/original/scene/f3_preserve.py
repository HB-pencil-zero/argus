import bpy,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
def snap(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);s=bpy.context.scene
 out={}
 for o in s.objects:
  if o.type=='VOLUME' or any(m.type=='FLUID' for m in o.modifiers) or o.name.startswith('Cool smoke'):continue
  if o.name.startswith('Gust'):continue
  rec={'loc':list(o.location),'rotation':list(o.rotation_euler),'scale':list(o.scale),'hidden':o.hide_render}
  if o.animation_data and o.animation_data.action:rec['curves']=[(f.data_path,f.array_index,[(list(k.co)) for k in f.keyframe_points]) for f in o.animation_data.action.fcurves]
  if o.type=='LIGHT':
   rec['color']=list(o.data.color)
   if o.data.animation_data:rec['lightcurves']=[(f.data_path,[(list(k.co)) for k in f.keyframe_points]) for f in o.data.animation_data.action.fcurves]
   else:rec['energy']=o.data.energy
  out[o.name]=rec
 return out
before=snap(O/'f3_base.blend');after=snap(O/'scene.blend');differences=[k for k,v in before.items() if after.get(k)!=v]
report={'protected_objects':len(before),'differences':differences}
print(json.dumps(report));(O/'f3_preservation.json').write_text(json.dumps(report,indent=2))
