import bpy,sys
sys.path.insert(0,'.')
from make_scene import gpu,OUT
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));gpu();s=bpy.context.scene
v=bpy.data.volumes[0];v.frame_offset=20;v.frame_duration=25;v.sequence_mode='REPEAT'
for f in [1,80,160,240]:
 s.frame_set(f);s.render.filepath=str(OUT/'preview'/('%04d.png'%f));bpy.ops.render.render(write_still=True)
