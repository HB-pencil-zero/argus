"""Runs inside CPU Blender. Bounding footprints measure framing, not occlusion."""
import json
import re
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ENV = re.compile(r'backdrop|background|cyclorama|studio|floor|ground|table|softbox|light.?card|bounce|flag|reflector|proxy|collision|collider|effector|inflow|outflow|emitter|cutter|holdout|shadow.?catcher|distant|defocused|soft.?box|dew \d|shelf upright|warm practical|walnut counter', re.I)
VESSEL = re.compile(r'bottle|decanter|pitcher|carafe|tumbler|goblet|coupe|tank|beaker|vessel|glass|cup|flute|aquarium|katakuchi|highball|crystal|bordeaux|stemware|chalice|snifter|mug', re.I)
LIQUID = re.compile(r'\b(?:liquid|beverage|fluid|pour|stream|meniscus|bulk|wine|matcha|juice|honey|coffee|espresso|milk|water|ink|cola|champagne)\b', re.I)


def words(text):
    return set(re.findall(r'[a-z]{3,}', re.sub(r'([a-z])([A-Z])', r'\1 \2', text).lower()))


def bigger(obj):
    sides = sorted(map(abs, obj.dimensions), reverse=True)
    return sides[0] * sides[1]


def subjects(scene, brief):
    tokens = words(brief) - set('the and with render scene real light shot for use frame make from surface'.split())
    ranked = []
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.hide_render or not obj.visible_camera:
            continue
        name = obj.name
        domain = any(mod.type == 'FLUID' and mod.fluid_type == 'DOMAIN' and mod.domain_settings and mod.domain_settings.domain_type == 'LIQUID' for mod in obj.modifiers)
        if not domain and (ENV.search(name) or all(col.hide_render for col in obj.users_collection)):
            continue
        vessel = VESSEL.search(name)
        liquid = domain or (LIQUID.search(name) and not re.search(r'ice |dipper|foil|wheel|cap |label|engraving|rack|shelf|shelves|cellar|cork|crate|barrel', name, re.I) and (not vessel or re.search('reservoir|liquid|meniscus|fluid', name, re.I)))
        role = 'domain' if domain else 'liquid' if liquid else 'vessel' if vessel else 'mesh'
        ranked.append((role, bool(words(name) & tokens), bigger(obj), name))
    ranked.sort(key=lambda item: (item[1], item[2]), reverse=True)
    selected = set()
    for role, limit in [('domain', 6), ('liquid', 6), ('vessel', 12), ('mesh', 8)]:
        selected.update(item[3] for item in [item for item in ranked if item[0] == role][:limit])
    selected.update(item[3] for item in sorted(ranked, key=lambda item: item[2], reverse=True)[:4])
    return {name: role for role, _, _, name in ranked if name in selected}


def footprint(obj, camera_view, projection, near, far, role):
    matrix = camera_view @ obj.matrix_world
    corners = [matrix @ Vector(co) for co in obj.bound_box]
    visible = [point for point in corners if near <= -point.z <= far]
    for index, start in enumerate(corners):
        for other in (index ^ 1, index ^ 3, index ^ 4):
            if index >= other:
                continue
            end = corners[other]
            for plane in (-near, -far):
                if (start.z-plane) * (end.z-plane) < 0:
                    visible.append(start.lerp(end, (plane-start.z)/(end.z-start.z)))

    def uv(point):
        hom = projection @ point.to_4d()
        return ((1+hom.x/hom.w)/2, (1-hom.y/hom.w)/2)

    coords = list(map(uv, visible))
    box = [min(x for x,y in coords), min(y for x,y in coords), max(x for x,y in coords), max(y for x,y in coords)] if coords else [0.0]*4
    left, top, right, bottom = box
    area = max(0, min(1,right)-max(0,left))*max(0, min(1,bottom)-max(0,top))
    result = {'box': [round(val,5) for val in box], 'visible_fraction': round(area/max(1e-12,(right-left)*(bottom-top)),5),
              'screen_area': round(area,6), 'edges': [edge for edge, flag in zip(('left','top','right','bottom'), (left<=0,top<=0,right>=1,bottom>=1)) if area and flag]}
    if role in ('domain','liquid') and area and obj.type == 'MESH':
        verts = obj.data.vertices
        points = []
        for index in range(0,len(verts),max(1,(len(verts)+95)//96)):
            point = matrix @ verts[index].co
            if near <= -point.z <= far:
                xx, yy = uv(point)
                if 0 < xx < 1 and 0 < yy < 1:
                    points.append([round(xx,4),round(yy,4)])
        result.update(vertices=len(verts), samples=points)
    return result


def main():
    config = json.loads(Path(sys.argv[-1]).read_text())
    scene = bpy.context.scene
    chosen = subjects(scene, config['brief'])
    output = {'fps': scene.render.fps / scene.render.fps_base, 'objects': chosen, 'samples': {}}
    for number in config['frames']:
        scene.frame_set(number)
        graph = bpy.context.evaluated_depsgraph_get()
        cam = scene.camera.evaluated_get(graph)
        view = cam.matrix_world.normalized().inverted()
        render = scene.render
        proj = cam.calc_matrix_camera(graph, x=render.resolution_x, y=render.resolution_y, scale_x=render.pixel_aspect_x, scale_y=render.pixel_aspect_y)
        measures = {}
        for name, role in chosen.items():
            obj = scene.objects[name].evaluated_get(graph)
            if obj.hide_render or not len(obj.data.vertices):
                measures[name] = {'box':[0]*4,'visible_fraction':0,'screen_area':0,'edges':[], 'unavailable': True}
            else:
                measures[name] = footprint(obj, view, proj, cam.data.clip_start, cam.data.clip_end, role)
        output['samples'][number] = measures
    Path(config['output']).write_text(json.dumps(output, separators=(',',':'), allow_nan=False))


main()
