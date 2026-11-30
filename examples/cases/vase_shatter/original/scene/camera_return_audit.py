import bpy,json
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
scene=bpy.context.scene;scene.frame_set(1);graph=bpy.context.evaluated_depsgraph_get();o=bpy.data.objects['Shot framing return | render only']
print('RETURN',list(o.location),list(o.dimensions),o.hide_render,o.visible_camera,o.get('opening_edge_coverage'),list(o.rotation_euler),flush=True)
print('CAM',list(scene.camera.location),list(scene.camera.rotation_euler),scene.camera.data.shift_x,flush=True)
print('BOUND', [list(world_to_camera_view(scene,scene.camera,o.matrix_world@Vector(c))) for c in o.bound_box],flush=True)
