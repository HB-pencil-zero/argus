import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=os.path.join(m.OUT,'fresh_sim.blend'))
ob=bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'];d=ob.modifiers[0].domain_settings
src=os.path.join(m.CACHE,'wine_final_144');dst=os.path.join(m.CACHE,'wine_preview_48');os.makedirs(dst,exist_ok=True)
for sub in ['config','data']:
 os.makedirs(os.path.join(dst,sub),exist_ok=True)
 for fn in os.listdir(os.path.join(src,sub)):
  if int(fn.rsplit('_',1)[1].split('.')[0])<=48:
   target=os.path.join(dst,sub,fn)
   if not os.path.exists(target):os.link(os.path.join(src,sub,fn),target)
d.cache_directory=dst;d.cache_frame_end=48;d.cache_frame_pause_data=48;bpy.context.view_layer.objects.active=ob;ob.select_set(True)
bpy.ops.fluid.bake_mesh();print('EARLY_MESH_DONE',flush=True)
bpy.ops.wm.open_mainfile(filepath=m.BLEND)
ob=bpy.data.objects['WINE • MANTAFLOW LIQUID DOMAIN'];ob.modifiers[0].domain_settings.cache_directory=dst
bpy.data.objects['DECANTER WINE • MANTAFLOW RESERVOIR'].hide_render=True
m.gpu();s=bpy.context.scene;s.cycles.samples=64;s.frame_set(48);s.render.filepath=os.path.join(m.OUT,'preview','early_fluid','0048.png');bpy.ops.render.render(write_still=True)
