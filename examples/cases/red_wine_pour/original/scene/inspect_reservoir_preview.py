import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
from refine_scene import refine
bpy.ops.wm.open_mainfile(filepath=os.path.join(m.OUT,'decanter_sim.blend'));ob=bpy.data.objects['DECANTER WINE • MANTAFLOW RESERVOIR'];d=ob.modifiers[0].domain_settings
src=os.path.join(m.CACHE,'decanter_final_72');dst=os.path.join(m.CACHE,'decanter_preview');os.makedirs(dst,exist_ok=True)
for sub in ['config','data']:
 os.makedirs(os.path.join(dst,sub),exist_ok=True)
 for f in os.listdir(os.path.join(src,sub)):
  if int(f.rsplit('_',1)[1].split('.')[0])<=48:
   target=os.path.join(dst,sub,f)
   if not os.path.exists(target):os.link(os.path.join(src,sub,f),target)
d.cache_directory=dst;d.cache_frame_end=48;d.cache_frame_pause_data=48;bpy.context.view_layer.objects.active=ob;ob.select_set(True);bpy.ops.fluid.bake_mesh();path=os.path.join(m.OUT,'decanter_preview.blend');bpy.ops.wm.save_as_mainfile(filepath=path)
bpy.ops.wm.open_mainfile(filepath=os.path.join(m.OUT,'fluid_preview.blend'))
with bpy.data.libraries.load(path,link=False) as (src,dst):dst.objects=['DECANTER WINE • MANTAFLOW RESERVOIR']
for ob in dst.objects:
 bpy.context.collection.objects.link(ob);ob.data.materials.clear();ob.data.materials.append(bpy.data.materials['Wine • ruby transmission / Beer–Lambert absorption'])
refine(2);m.gpu();s=bpy.context.scene;s.frame_set(48);s.cycles.samples=96;s.render.filepath=os.path.join(m.OUT,'preview','combined_0048.png');bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(m.OUT,'combined_preview.blend'))
