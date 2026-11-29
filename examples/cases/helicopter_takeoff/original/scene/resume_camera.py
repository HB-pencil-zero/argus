import sys, os
sys.path.insert(0, os.getcwd())
import make_scene as m
import bpy
bpy.ops.wm.open_mainfile(filepath=str(m.ROOT/'out/scene.blend'))
bpy.app.handlers.frame_change_pre.clear()
m.track_departure_camera(bpy.context.scene)
m.audit_flight(bpy.context.scene,bpy.data.objects['RESCUE 07 • aircraft motion rig • metres'])
bpy.app.handlers.frame_change_pre.append(m.update_physics)
bpy.context.scene.frame_set(1)
m.setup_render(64)
bpy.ops.wm.save_as_mainfile(filepath=str(m.ROOT/'out/scene.blend'))
