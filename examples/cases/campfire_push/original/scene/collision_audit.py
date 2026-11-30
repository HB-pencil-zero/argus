import bpy,json,sys,hashlib
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False)
def settings(x):
 d={}
 for p in x.bl_rna.properties:
  if p.identifier=='rna_type' or p.identifier.endswith('_grid') or p.type=='COLLECTION':continue
  try:
   v=getattr(x,p.identifier)
   if isinstance(v,(str,bool,int,float)):d[p.identifier]=v
   elif hasattr(v,'to_list'):d[p.identifier]=v.to_list()
   elif p.is_array:d[p.identifier]=list(v)
   elif hasattr(v,'name'):d[p.identifier]=v.name
  except:pass
 return d
rep={'blender':bpy.app.version_string,'fluid':[],'volumes':[],'collider_candidates':[],'assets':[]}
for o in bpy.context.scene.objects:
 for m in o.modifiers:
  if m.type=='FLUID':
   x=getattr(m,m.fluid_type.lower()+'_settings',None);rep['fluid'].append({'object':o.name,'type':m.fluid_type,'settings':settings(x) if x else {},'matrix':[list(x) for x in o.matrix_world],'dims':list(o.dimensions),'hidden':[o.hide_render,o.hide_viewport]})
 if o.type=='VOLUME':rep['volumes'].append({'object':o.name,'data':settings(o.data),'matrix':[list(x) for x in o.matrix_world],'materials':[m.name for m in o.data.materials],'hidden':[o.hide_render,o.hide_viewport]})
 if o.name.startswith(('Fire ring moss stone','Fractured charred pine log')):
  rep['collider_candidates'].append({'name':o.name,'dimensions':list(o.dimensions),'matrix':[list(x) for x in o.matrix_world],'vertices':len(o.data.vertices),'bbox': [list(o.matrix_world@Vector(v)) for v in o.bound_box]})
rep['assets']=[{'name':i.name,'file':i.filepath,'size':list(i.size),'packed':bool(i.packed_file)} for i in bpy.data.images]
rep['collections']=[{'name':c.name,'hidden':[c.hide_render,c.hide_viewport]} for c in bpy.data.collections]
(O/'collision_before_inventory.json').write_text(json.dumps(rep,indent=2))
print(json.dumps({k:v for k,v in rep.items() if k not in ['assets','collections']},indent=2),flush=True)
# Durable authored set asset: strip all external simulation dependencies, retaining
# the proven camera, animations, geometry, textures, lights and exact flame material.
for o in list(bpy.context.scene.objects):
 if o.type=='VOLUME' or any(m.type=='FLUID' for m in o.modifiers):bpy.data.objects.remove(o,do_unlink=True)
for v in list(bpy.data.volumes):
 if not v.users:bpy.data.volumes.remove(v)
bpy.data.materials['F3 density and flame independent transfer'].use_fake_user=True
bpy.context.scene['set_asset_role']='Durable authored forest set, no cached physics. Exact existing cinematography retained.'
bpy.ops.wm.save_as_mainfile(filepath=str(O/'forest_set.blend'))
