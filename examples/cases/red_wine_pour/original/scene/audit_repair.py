import bpy,os,json
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=os.path.abspath('out/scene_base.blend'))
s=bpy.context.scene
for ob in s.objects:
 for md in ob.modifiers:
  if md.type=='FLUID' and md.fluid_type=='DOMAIN':md.domain_settings.cache_directory='@ARGUS_TMP@/argus_v62_red_wine_pour_r0_g0/'+('wine_final_144' if ob.name.startswith('WINE') else 'decanter_final_72')
s.frame_set(1)
r={'collections':[c.name for c in bpy.data.collections],'images':[{'name':i.name,'size':list(i.size),'packed':bool(i.packed_file),'filepath':i.filepath} for i in bpy.data.images], 'objects':[]}
for ob in s.objects:
 r['objects'].append({'name':ob.name,'type':ob.type,'origin':list(ob.location),'dimensions':list(ob.dimensions),'bounds_world':[list(ob.matrix_world@Vector(p)) for p in ob.bound_box],'materials':[m.name for m in ob.data.materials] if hasattr(ob.data,'materials') else []})
json.dump(r,open('out/repair_asset_audit.json','w'),indent=2)
print('AUDIT',len(r['objects']),r['images'])
