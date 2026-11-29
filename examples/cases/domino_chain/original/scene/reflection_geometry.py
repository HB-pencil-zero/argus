"""Mirror-family audit for visible broad faces through the full camera orbit."""
import bpy
import json
import math
import os
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
scene = bpy.context.scene
dominoes = [obj for obj in scene.objects if obj.rigid_body and obj.data.materials[0].name == 'Deep petrol lacquer']
sources = [obj for obj in scene.objects if obj.type == 'LIGHT' and obj.data.type == 'AREA']
strip = bpy.data.objects.get('Soft neutral reflection strip')
if strip:
    sources.append(strip)
records = []
for frame in [1, 40, 80, 120, 160, 200, 240]:
    scene.frame_set(frame)
    for obj in dominoes:
        view = (scene.camera.matrix_world.translation - obj.matrix_world.translation).normalized()
        normal = obj.matrix_world.to_quaternion() @ Vector((1, 0, 0))
        if normal.dot(view) < 0:
            normal = -normal
        reflected = 2 * normal.dot(view) * normal - view
        source_angles = {}
        for source in sources:
            direction = source.location - obj.matrix_world.translation
            distance = direction.length
            angle = math.degrees(reflected.angle(direction.normalized()))
            width = source.data.size if source.type == 'LIGHT' else source['width_m']
            angular_width = math.degrees(2 * math.atan(width / (2 * distance)))
            source_angles[source.name] = {'mirror_offset_degrees': angle, 'width_degrees': angular_width, 'inside_rough_lobe': angle < angular_width / 2 + 20}
        records.append({'frame': frame, 'domino': obj.name, 'normal': list(normal), 'view': list(view), 'mirror_direction': list(reflected), 'sources': source_angles})
json.dump(records, open(ROOT + '/out/reflection_geometry.json', 'w'), indent=2)
print('Reflection model sampled', len(records), 'visible broad-face normals')
