import runpy,bpy
ns=runpy.run_path('make_scene.py')
bpy.ops.wm.open_mainfile(filepath='out/preserved_scene.blend')
bpy.app.handlers.frame_change_pre.clear()
r=bpy.data.objects['RESCUE 07 • aircraft motion rig • metres']
ns['key_trajectory'](r)
ns['audit_flight'](bpy.context.scene,r)
