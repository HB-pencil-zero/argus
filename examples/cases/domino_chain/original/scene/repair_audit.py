"""Read-only geometry, shader and embedded-cache audit of the supplied scene."""
import bpy
import collections
import json
import os
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
scene = bpy.context.scene
dominoes = [obj for obj in scene.objects if obj.rigid_body and obj.name.startswith(('Domino_', 'Branch'))]
report = {
    'objects': [],
    'collections': {collection.name: len(collection.objects) for collection in bpy.data.collections},
    'images': [],
    'materials': {},
    'lights': [],
    'samples': {},
    'rigid_body_count': len(dominoes),
    'cache_is_baked': scene.rigidbody_world.point_cache.is_baked,
}
for obj in scene.objects:
    report['objects'].append({
        'name': obj.name, 'type': obj.type, 'dimensions_m': list(obj.dimensions),
        'origin_m': list(obj.location),
        'materials': [slot.material.name if slot.material else None for slot in obj.material_slots],
        'polygon_material_counts': dict(collections.Counter(poly.material_index for poly in obj.data.polygons)) if obj.type == 'MESH' else {},
    })
for image in bpy.data.images:
    report['images'].append({'name': image.name, 'path': image.filepath, 'size': list(image.size), 'packed': bool(image.packed_file), 'float': image.is_float})
for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    principal = material.node_tree.nodes.get('Principled BSDF')
    if principal:
        inputs = {}
        for socket in principal.inputs:
            if hasattr(socket, 'default_value'):
                value = socket.default_value
                inputs[socket.name] = {'identifier': socket.identifier, 'value': list(value) if hasattr(value, '__len__') else value, 'linked': socket.is_linked}
        report['materials'][material.name] = {'inputs': inputs, 'material_animation': bool(material.animation_data), 'node_animation': bool(material.node_tree.animation_data), 'drivers': len(material.node_tree.animation_data.drivers) if material.node_tree.animation_data else 0}
for obj in scene.objects:
    if obj.type == 'LIGHT':
        report['lights'].append({'name': obj.name, 'location': list(obj.location), 'rotation': list(obj.rotation_euler), 'type': obj.data.type, 'power': obj.data.energy, 'color': list(obj.data.color), 'size': getattr(obj.data, 'size', None), 'size_y': getattr(obj.data, 'size_y', None)})
for frame in [1, 40, 80, 120, 160, 200, 240]:
    scene.frame_set(frame)
    report['samples'][str(frame)] = {
        obj.name: {'matrix': [value for row in obj.matrix_world for value in row],
                   'mass': obj.rigid_body.mass, 'friction': obj.rigid_body.friction,
                   'collision': obj.rigid_body.collision_shape,
                   'margin': obj.rigid_body.collision_margin,
                   'animation': bool(obj.animation_data)} for obj in dominoes
    }
    report['samples'][str(frame)]['marble'] = list(bpy.data.objects['FINISH | simulated steel marble'].matrix_world.translation)
scene.frame_set(1)
json.dump(report, open(os.environ.get('ARGUS_AUDIT_OUT', ROOT + '/out/repair_base_audit.json'), 'w'), indent=2)
print('AUDIT', len(dominoes), 'rigid dominoes. Cache baked', report['cache_is_baked'], flush=True)
