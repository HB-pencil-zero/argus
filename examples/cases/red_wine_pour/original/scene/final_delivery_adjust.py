import bpy,sys,os
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;s.camera.data.lens=50
for ob in bpy.data.objects:
 for md in ob.modifiers:
  if md.type=='FLUID' and md.fluid_type=='DOMAIN':md.domain_settings.cache_directory=os.path.realpath(bpy.path.abspath(md.domain_settings.cache_directory))
s.frame_set(80);bpy.ops.wm.save_as_mainfile(filepath=m.BLEND,relative_remap=False)
