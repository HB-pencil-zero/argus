import bpy,os
s=bpy.context.scene;s.cycles.samples=128;s.cycles.adaptive_threshold=.012
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath('out/scene.blend'))
