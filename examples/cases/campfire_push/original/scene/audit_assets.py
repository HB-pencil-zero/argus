import bpy, os, json
from mathutils import Vector
A='@ARGUS_ASSETS@/sky'
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
report={}
for typ,names in [('models',['pine_tree_01','fir_tree_01','fir_sapling_medium','rock_moss_set_01','tree_stump_01','grass_medium_01','grass_medium_02','grass_bermuda_01']),('textures',['brown_mud_leaves_01','leafy_grass'])]:
 for name in names:
  path=os.path.join(A,typ,name)
  blend=next(os.path.join(path,x) for x in os.listdir(path) if x.endswith('.blend'))
  with bpy.data.libraries.load(blend,link=False) as (src,dst):
   print('LIBRARY',name,'objects',list(src.objects),'collections',list(src.collections),'materials',list(src.materials),flush=True)
   dst.objects=src.objects
  objects=[]
  for o in dst.objects:
   if o is None:continue
   bpy.context.scene.collection.objects.link(o)
  bpy.context.view_layer.update()
  for o in dst.objects:
   if o is None:continue
   objects.append(dict(name=o.name,type=o.type,dim=list(o.dimensions),loc=list(o.location),scale=list(o.scale),verts=len(o.data.vertices) if o.type=='MESH' else 0,materials=[s.material.name if s.material else '' for s in o.material_slots]))
  report[name]={'blend':blend,'objects':objects}
  for o in dst.objects:
   if o:bpy.data.objects.remove(o,do_unlink=True)
report['images']=[{'name':im.name,'path':bpy.path.abspath(im.filepath),'size':list(im.size)} for im in bpy.data.images]
report['hdri']=os.listdir(A+'/hdri')
with open('out/asset_audit.json','w') as f:json.dump(report,f,indent=2)
print(json.dumps(report,indent=2),flush=True)
