import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND)
s=bpy.context.scene;s.cycles.samples=96
for ob in bpy.data.objects:
 for md in ob.modifiers:
  if md.type=='FLUID' and md.fluid_type=='DOMAIN':
   md.domain_settings.cache_directory=os.path.join(m.CACHE,'wine_final_144' if ob.name.startswith('WINE') else 'decanter_final_72')
   md.show_viewport=True;md.show_render=True
s.frame_set(80);bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=m.BLEND,relative_remap=False)
