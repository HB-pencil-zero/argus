import bpy,json,sys
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/floor_base.blend'),load_ui=False)
s=bpy.context.scene
report={'objects':[],'images':[],'volumes':[],'settings':{k:getattr(s.cycles,k) for k in ['samples','adaptive_threshold','adaptive_min_samples','volume_bounces','volume_step_rate','transparent_max_bounces']}}
for o in s.objects:
 if o.type=='MESH' and any(t in o.name.lower() for t in ['floor','log','ash','needle','root','stone','stump']):
  report['objects'].append(dict(name=o.name,verts=len(o.data.vertices),dim=list(o.dimensions),loc=list(o.location),rot=list(o.rotation_euler),scale=list(o.scale),hidden=o.hide_render,materials=[m.name for m in o.data.materials],mods=[m.type for m in o.modifiers]))
 if o.type=='VOLUME':report['volumes'].append(dict(name=o.name,path=o.data.filepath,loc=list(o.location),scale=list(o.scale)))
for im in bpy.data.images:report['images'].append(dict(name=im.name,path=im.filepath,size=list(im.size)))
(R/'out/floor_before_audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
