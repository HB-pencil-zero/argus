"""Emitter ablation and linear diffuse/glossy passes on a disposable scene copy."""
import bpy
import os
import sys
import importlib.util

ROOT = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('pipeline', ROOT + '/make_scene.py')
pipeline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipeline)
scene = pipeline.configure()
role = os.environ.get('ARGUS_LIGHT_ROLE')
if role:
    for obj in scene.objects:
        if obj.type == 'LIGHT':
            obj.hide_render = obj.name != role
    for name in ['Soft neutral reflection strip', 'Warm lamp bulb']:
        obj = bpy.data.objects.get(name)
        if obj:
            obj.hide_render = True
    for node in scene.world.node_tree.nodes:
        if node.type == 'BACKGROUND':
            node.inputs['Strength'].default_value = 0
    if role == 'Cool background depth panel':
        bpy.data.objects[role].data.energy = 3000
frame = int(os.environ.get('ARGUS_DIAGNOSTIC_FRAME', '80'))
scene.frame_set(frame)
layer = bpy.context.view_layer
layer.use_pass_diffuse_color = True
layer.use_pass_diffuse_direct = True
layer.use_pass_glossy_direct = True
layer.use_pass_glossy_indirect = True
layer.use_pass_object_index = True
layer.use_pass_normal = True
dominoes = sorted([obj for obj in scene.objects if obj.rigid_body and obj.name.startswith(('Domino_', 'Branch'))], key=lambda obj: obj.name)
for index, obj in enumerate(dominoes, 1):
    obj.pass_index = index
scene.use_nodes = True
tree = scene.node_tree
tree.nodes.clear()
passes = tree.nodes.new('CompositorNodeRLayers')
output = tree.nodes.new('CompositorNodeOutputFile')
output.base_path = os.environ.get('ARGUS_PASS_DIR', pipeline.TMP + '/reflection_passes')
output.format.file_format = 'OPEN_EXR'
output.format.color_depth = '32'
output.file_slots.clear()
for name in ['DiffCol', 'DiffDir', 'GlossDir', 'GlossInd', 'IndexOB', 'Normal']:
    output.file_slots.new(name)
    tree.links.new(passes.outputs[name], output.inputs[name])
folder = os.environ.get('ARGUS_DIAGNOSTIC_DIR', ROOT + '/out/preview/baseline')
os.makedirs(folder, exist_ok=True)
frames = [int(value) for value in os.environ.get('ARGUS_DIAGNOSTIC_FRAMES', str(frame)).split(',')]
metadata = {}
for frame in frames:
    scene.frame_set(frame)
    metadata[str(frame)] = {str(obj.pass_index): {'name': obj.name, 'teal': obj.data.materials[0].name == 'Deep petrol lacquer', 'normal': list(obj.matrix_world.to_quaternion() @ __import__('mathutils').Vector((1, 0, 0)))} for obj in dominoes}
    scene.render.filepath = folder + '/%04d.png' % frame
    bpy.ops.render.render(write_still=True)
import json
json.dump(metadata, open(output.base_path + '/face_metadata.json', 'w'), indent=2)
if os.environ.get('ARGUS_PASS_ONLY') == '1':
    sys.exit(0)
scene.use_nodes = False
folder = os.environ.get('ARGUS_ABLATION_DIR', ROOT + '/out/preview/ablation')
os.makedirs(folder, exist_ok=True)
for name in ['Large warm window', 'Cool sky return', 'Narrow golden edge', 'Soft neutral reflection strip']:
    obj = bpy.data.objects.get(name)
    if obj is None:
        continue
    obj.hide_render = True
    scene.render.filepath = folder + '/' + name.replace(' ', '_') + '_off.png'
    bpy.ops.render.render(write_still=True)
    obj.hide_render = False
background = next(node for node in scene.world.node_tree.nodes if node.type == 'BACKGROUND')
power = background.inputs['Strength'].default_value
background.inputs['Strength'].default_value = 0
scene.render.filepath = folder + '/World_off.png'
bpy.ops.render.render(write_still=True)
background.inputs['Strength'].default_value = power
