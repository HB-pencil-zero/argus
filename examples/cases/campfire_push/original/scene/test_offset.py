import bpy
bpy.ops.wm.open_mainfile(filepath='out/scene.blend');s=bpy.context.scene;o=bpy.data.objects['Real Mantaflow combustion domain'];d=o.modifiers[0].domain_settings
for offset in [0,60,-60]:
 d.cache_frame_offset=offset;s.frame_set(79);s.frame_set(80);bpy.context.view_layer.update();print('OFFSET',offset,'bounds',tuple(o.dimensions),flush=True)
