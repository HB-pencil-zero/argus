import bpy,json
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'hero_base.blend'),load_ui=False)
s=bpy.context.scene
report={'objects':[],'images':[],'volumes':[],'materials':[]}
for o in s.objects:
 if any(k in o.name.lower() for k in ['log','stone','ash bed','floor','fill','bounce']):
  report['objects'].append(dict(name=o.name,type=o.type,location=list(o.location),rotation=list(o.rotation_euler),scale=list(o.scale),dimensions=list(o.dimensions),bounds=[list(v) for v in o.bound_box],materials=[m.name for m in o.data.materials] if o.type=='MESH' else [],energy=o.data.energy if o.type=='LIGHT' else None))
 if o.type=='VOLUME':report['volumes'].append({'name':o.name,'path':o.data.filepath})
for im in bpy.data.images:
 if im.source=='FILE':report['images'].append({'name':im.name,'path':im.filepath})
for name in ['Damp scanned leaf litter with ash clearing','Scanned bark carbonized with glowing fissures']:
 m=bpy.data.materials.get(name)
 if m: report['materials'].append({'name':name,'nodes':[(n.name,n.type) for n in m.node_tree.nodes]})
(O/'hero_before_audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
