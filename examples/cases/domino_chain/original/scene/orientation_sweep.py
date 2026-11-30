"""Static non-rigid copies test lacquer from upright through 90-degree falls."""
import bpy
import importlib.util
import math
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('pipeline', ROOT + '/make_scene.py')
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)
scene = pipeline.configure()
scene.frame_set(1)
body_source = bpy.data.objects['Domino_050']
pip_source = next(iter(body_source.children))
for obj in scene.objects:
    if obj.name.startswith(('Domino_', 'Branch', 'FINISH', 'Finish guide')):
        obj.hide_render = True
for index, degrees in enumerate(range(0, 91, 15)):
    angle = math.radians(degrees)
    body = bpy.data.objects.new('Orientation %02d degrees' % degrees, body_source.data)
    scene.collection.objects.link(body)
    body.location = ((index - 3) * .065, .025 * math.sin(angle), .025 * math.cos(angle) + .004 * math.sin(angle) + .0003)
    body.rotation_euler = (0, -angle, -math.pi / 2)
    pips = bpy.data.objects.new('Orientation white pips %02d' % degrees, pip_source.data)
    scene.collection.objects.link(pips)
    pips.parent = body
    pips.location = (0, 0, 0)
camera = bpy.data.objects.new('Static orientation test camera', scene.camera.data.copy())
scene.collection.objects.link(camera)
scene.camera = camera
camera.location = (.13, -.60, .225)
pipeline.aim(camera, (0, -.02, .016))
camera.data.dof.focus_object = None
camera.data.dof.focus_distance = (camera.location - __import__('mathutils').Vector((0, -.02, .016))).length
scene.render.use_motion_blur = False
folder = os.environ['ARGUS_ORIENTATION_DIR']
os.makedirs(folder, exist_ok=True)
scene.render.filepath = folder + '/orientation_0_to_90.png'
bpy.ops.render.render(write_still=True)
