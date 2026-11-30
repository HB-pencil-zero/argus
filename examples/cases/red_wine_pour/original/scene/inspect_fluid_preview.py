import bpy,sys,os,shutil
sys.path.insert(0,os.getcwd());import make_scene as m
from refine_scene import refine
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene;ob=bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'];d=ob.modifiers[0].domain_settings
src=os.path.join(m.CACHE,'wine_final_144');dst=os.path.join(m.CACHE,'wine_final_preview');os.makedirs(dst,exist_ok=True)
for sub in ['config','data']:
 os.makedirs(os.path.join(dst,sub),exist_ok=True)
 for f in os.listdir(os.path.join(src,sub)):
  if int(f.rsplit('_',1)[1].split('.')[0])<=48:
   target=os.path.join(dst,sub,f)
   if not os.path.exists(target):os.link(os.path.join(src,sub,f),target)
d.cache_directory=dst;d.cache_frame_end=48;d.cache_frame_pause_data=48;bpy.context.view_layer.objects.active=ob;ob.select_set(True)
print('MESH_PREVIEW_START',d.has_cache_baked_data,flush=True);bpy.ops.fluid.bake_mesh();print('MESH_PREVIEW_DONE',flush=True)
refine(2);m.gpu();s.frame_set(48);s.cycles.samples=64;s.render.filepath=os.path.join(m.OUT,'preview','fluid_corrected_0048.png');bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(m.OUT,'fluid_preview.blend'))
