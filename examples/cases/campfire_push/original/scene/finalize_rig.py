import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,ROOT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
for o in list(s.objects):
 if any(m.type=='FLUID' for m in o.modifiers):bpy.data.objects.remove(o,do_unlink=True)
for c in list(bpy.data.collections):
 if c.name.startswith('INSPECTABLE'):bpy.data.collections.remove(c)
with bpy.data.libraries.load(str(OUT/'simulation_refined.blend'),link=False) as (src,dst):dst.objects=src.objects
c=bpy.data.collections.new('INSPECTABLE Mantaflow refined source rig');s.collection.children.link(c)
for o in dst.objects:
 if not o:continue
 c.objects.link(o);o.hide_render=True;o.hide_viewport=True
 for m in o.modifiers:
  if m.type=='FLUID' and m.fluid_type=='DOMAIN':m.domain_settings.cache_directory=str(ROOT/'tmp/cache_refined');m.domain_settings.cache_frame_offset=0
c.hide_render=True;c.hide_viewport=True
s['simulation']='Actual Mantaflow GAS with four BOTH/INFLOW fuel sources; 112 base resolution, 300 baked frames, preroll 60, wind velocity (.1,.025,.7); local tmp/cache_refined mapped to out/fire_refined'
s['cache_validation']='out/refined_cache_validation.json'
s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
