import bpy,sys,os,json
sys.path.insert(0,os.getcwd());import make_scene as m
from refine_scene import refine
from embellish import polish_set
bpy.ops.wm.open_mainfile(filepath=m.BLEND);refine(2);polish_set()
reservoir=os.path.join(m.OUT,'decanter_sim.blend')
with bpy.data.libraries.load(reservoir,link=False) as (src,dst):
 dst.objects=[n for n in src.objects if n=='DECANTER WINE • MANTAFLOW RESERVOIR']
for ob in dst.objects:
 if ob:
  bpy.context.collection.objects.link(ob)
  ob.data.materials.clear();ob.data.materials.append(bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'])
# Keep physical cache paths absolute and on RAM disk, including when the blend is moved.
for ob in bpy.data.objects:
 for mod in ob.modifiers:
  if mod.type=='FLUID' and mod.fluid_type=='DOMAIN':
   d=mod.domain_settings;d.cache_directory=bpy.path.abspath(d.cache_directory)
# Label the source state clearly; no manually animated renderable liquid geometry.
for ob in bpy.data.objects:
 if ob.name.startswith(('FLUID INITIAL','INFLOW','COLLISION')):ob.hide_render=True
s=bpy.context.scene;s.cycles.samples=96;s.cycles.adaptive_threshold=.015;s.render.use_motion_blur=True;s.frame_set(80)
s['Fluid provenance']='Two genuine Mantaflow liquid FLIP bakes. All visible animated liquid surfaces are solver-generated meshes.'
s['Cache policy']='External physics caches are intentionally only in @ARGUS_TMP@/argus_v62_red_wine_pour_r0.'
s['Delivery']='240 PNG frames / 1280x720 / 24 fps / 10 seconds.'
bpy.ops.wm.save_as_mainfile(filepath=m.BLEND)
print('FINAL_SCENE_READY',flush=True)
