import bpy,json,math
from mathutils import Vector
from pathlib import Path
root=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'))
s=bpy.context.scene
report={'exposure':s.view_settings.exposure,'world_nodes':[],'lights':[],'objects':[],'images':[],'collections':[c.name for c in bpy.data.collections]}
for n in s.world.node_tree.nodes:
 d={'name':n.name,'type':n.type,'inputs':{i.name:str(i.default_value) for i in n.inputs if hasattr(i,'default_value')}}
 if n.type=='TEX_SKY':d.update(sky_type=n.sky_type,sun_elevation=n.sun_elevation,sun_rotation=n.sun_rotation,sun_disc=n.sun_disc)
 report['world_nodes'].append(d)
report['world_links']=[(l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name) for l in s.world.node_tree.links]
for o in bpy.data.objects:
 report['objects'].append({'name':o.name,'type':o.type,'dimensions':list(o.dimensions),'origin':list(o.location),'materials':[m.name for m in o.data.materials] if hasattr(o.data,'materials') else []})
 if o.type=='LIGHT':report['lights'].append({'name':o.name,'type':o.data.type,'energy':o.data.energy,'color':list(o.data.color),'rotation':list(o.rotation_euler),'toward_sun':list(o.rotation_euler.to_quaternion()@Vector((0,0,1)))})
for m in bpy.data.materials:
 if m.use_nodes and any(n.type in ('PRINCIPLED_VOLUME','VOLUME_SCATTER') for n in m.node_tree.nodes):
  report[m.name]=[{'name':n.name,'type':n.type,'inputs':{i.name:str(i.default_value) for i in n.inputs if hasattr(i,'default_value')}} for n in m.node_tree.nodes]
im=bpy.data.images.load('@ARGUS_ASSETS@/sink/blinds_4k.hdr',check_existing=True)
report['images']=[{'name':i.name,'filepath':i.filepath,'size':list(i.size)} for i in bpy.data.images]
(root/'out/current_asset_audit.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ('objects',)},indent=2))
