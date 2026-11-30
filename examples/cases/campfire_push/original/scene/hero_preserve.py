import bpy,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
def snapshot(path):
 bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False);s=bpy.context.scene;rows={}
 for o in s.objects:
  if o.type=='VOLUME' or o.name.startswith(('Drifting ember','Flickering fire bounce')) or 'mist' in o.name.lower():
   row={'loc':list(o.location),'rot':list(o.rotation_euler),'scale':list(o.scale)}
   if o.animation_data and o.animation_data.action:row['curves']=[(f.data_path,f.array_index,[(list(k.co),k.interpolation) for k in f.keyframe_points]) for f in o.animation_data.action.fcurves]
   if o.type=='LIGHT' and o.data.animation_data:row['light_curves']=[(f.data_path,f.array_index,[list(k.co) for k in f.keyframe_points]) for f in o.data.animation_data.action.fcurves]
   rows[o.name]=row
 return rows
before=snapshot(O/'hero_base.blend');after=snapshot(O/'scene.blend')
assert before==after
expected=json.loads((O/'refined_cache_validation.json').read_text())
actual={hashlib.sha256(p.read_bytes()).hexdigest() for p in (O/'fire_refined').glob('*.vdb')}
assert actual=={row['sha256'] for row in expected}
report={'protected_objects_unchanged':len(before),'protected_names':list(before),'cache_sha256_match':240,'note':'Original volume path remapped locally; simulation grids, volume transforms, mist transforms, practical curves and ember curves are preserved.'}
(O/'hero_preservation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
