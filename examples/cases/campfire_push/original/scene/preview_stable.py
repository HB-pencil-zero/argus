import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
v=bpy.data.objects['Mantaflow VDB playback'].data;v.filepath=str(OUT/'fire_stable/fire_0001.vdb')
# Far trees disappear into deeper mist instead of forming a horizon wall.
for o in list(s.objects):
 if o.name.startswith('Distant blue woodland'):bpy.data.objects.remove(o,do_unlink=True)
m=bpy.data.materials['Smooth blue atmospheric volume']
for n in m.node_tree.nodes:
 if n.type=='MAP_RANGE' and n.inputs['To Max'].default_value==2.5:
  n.inputs['From Min'].default_value=15;n.inputs['From Max'].default_value=70;n.inputs['To Max'].default_value=5
s.frame_set(1);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));s.render.filepath=str(OUT/'preview/stable_fire.png');bpy.ops.render.render(write_still=True)
