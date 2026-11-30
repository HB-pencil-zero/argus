import bpy,json,os
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False)
s=bpy.context.scene
report={'frames':[s.frame_start,s.frame_end], 'camera':s.camera.name, 'volumes':[], 'fluids':[], 'lights':[], 'missing_images':[]}
for o in s.objects:
 if o.type=='VOLUME':report['volumes'].append(dict(name=o.name,path=o.data.filepath,start=o.data.frame_start,offset=o.data.frame_offset,duration=o.data.frame_duration,loc=list(o.location),scale=list(o.scale)))
 if o.type=='LIGHT':report['lights'].append([o.name,o.data.energy])
 for m in o.modifiers:
  if m.type=='FLUID':report['fluids'].append([o.name,m.fluid_type,m.domain_settings.cache_directory if m.fluid_type=='DOMAIN' else m.flow_settings.flow_type])
for im in bpy.data.images:
 if im.source=='FILE':
  p=bpy.path.abspath(im.filepath)
  if not Path(p).exists():report['missing_images'].append(p)
print(json.dumps(report,indent=2),flush=True)
(R/'out/delivery_audit.json').write_text(json.dumps(report,indent=2))
