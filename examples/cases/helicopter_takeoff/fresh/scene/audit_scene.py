import bpy, json, os, time
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
root=Path(__file__).resolve().parent
s=bpy.context.scene
report={'start_epoch':time.time(),'objects':len(s.objects),'collections':[c.name for c in bpy.data.collections], 'images':[], 'selected_objects':[], 'cameras':[], 'lights':[]}
for im in bpy.data.images:
    report['images'].append({'name':im.name,'filepath':im.filepath,'size':list(im.size),'packed':bool(im.packed_file)})
for o in s.objects:
    if o.type=='LIGHT': report['lights'].append({'name':o.name,'type':o.data.type,'energy':o.data.energy,'color':list(o.data.color)})
    if o.type=='CAMERA': report['cameras'].append({'name':o.name,'lens':o.data.lens,'sensor_width':o.data.sensor_width,'dof':o.data.dof.use_dof,'fstop':o.data.dof.aperture_fstop})
    if any(w in o.name.lower() for w in ['tree','woodland','terrain','ridge','ground','field','helicopter','pad','dust']):
        report['selected_objects'].append({'name':o.name,'type':o.type,'dimensions':list(o.dimensions),'location':list(o.location),'materials':[m.name for m in o.data.materials] if hasattr(o.data,'materials') else [],'hide_render':o.hide_render,'vertices':len(o.data.vertices) if o.type=='MESH' else 0})
report['settings']={'engine':s.render.engine,'samples':s.cycles.samples,'bounces':[s.cycles.max_bounces,s.cycles.diffuse_bounces,s.cycles.glossy_bounces,s.cycles.transmission_bounces,s.cycles.volume_bounces,s.cycles.transparent_max_bounces], 'view':s.view_settings.view_transform,'look':s.view_settings.look,'world_nodes':[(n.name,n.type) for n in s.world.node_tree.nodes]}
report['projections']={}
for f in [1,240]:
    s.frame_set(f)
    report['projections'][str(f)]={'camera':list(s.camera.location),'woodland':[]}
    for o in s.objects:
        if 'woodland' in o.name.lower():
            corners=[world_to_camera_view(s,s.camera,o.matrix_world @ Vector(c)) for c in o.bound_box]
            report['projections'][str(f)]['woodland'].append({'name':o.name,'location':list(o.location),'pixel_bounds':[min(p.x for p in corners)*1280,min(p.y for p in corners)*720,max(p.x for p in corners)*1280,max(p.y for p in corners)*720]})
(root/'out/asset_audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ['selected_objects','projections']},indent=2))
print('SELECTED OBJECTS',json.dumps(report['selected_objects'][:18],indent=2))
