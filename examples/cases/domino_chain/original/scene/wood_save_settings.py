import bpy
s=bpy.context.scene;s.cycles.samples=512;s.cycles.adaptive_threshold=.004
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
