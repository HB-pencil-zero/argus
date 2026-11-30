import bpy,json,sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'corridor_base.blend'),load_ui=False)
s=bpy.context.scene
j={'objects':[],'mist':[],'camera':{},'images':[]}
for o in s.objects:
 if any(k in o.name.lower() for k in ['tree','stump','root','mist','canopy','atmosphere','understory']):
  j['objects'].append(dict(name=o.name,type=o.type,loc=list(o.location),dim=list(o.dimensions),scale=list(o.scale),rot=list(o.rotation_euler),hidden=o.hide_render,mesh=o.data.name if o.data else '',materials=[m.name for m in o.data.materials if m] if hasattr(o.data,'materials') else []))
 if o.type=='MESH' and any(k in o.name.lower() for k in ['mist','fog']):
  for m in o.data.materials:
   j['mist'].append(dict(object=o.name,mat=m.name,nodes=[dict(name=n.name,type=n.type,inputs={i.name:str(i.default_value) for i in n.inputs if hasattr(i,'default_value')},links=[(i.name,i.links[0].from_node.name) for i in n.inputs if i.is_linked]) for n in m.node_tree.nodes]))
for f in [61,180,300]:
 s.frame_set(f);j['camera'][f]=dict(loc=list(s.camera.location),rot=list(s.camera.rotation_euler),lens=s.camera.data.lens,fstop=s.camera.data.dof.aperture_fstop)
for im in bpy.data.images:j['images'].append(dict(name=im.name,path=im.filepath,packed=bool(im.packed_file)))
for o in s.objects:
 if o.type=='VOLUME':print('VOLUME',o.name,o.data.filepath)
(O/'corridor_audit.json').write_text(json.dumps(j,indent=2))
print('CAMERA',j['camera']);print('MIST',j['mist'])
for o in j['objects']:
 if 'Deep woodland' not in o['name']: print(o)
