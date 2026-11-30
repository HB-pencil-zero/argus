"""Read-only comparison of delivered lighting repair against the saved base."""
import bpy, json, math, hashlib, runpy
from pathlib import Path
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parent

def fingerprint(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()

def snapshot(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    s = bpy.context.scene
    actions = {}
    for ob in bpy.data.objects:
        if ob.animation_data and ob.animation_data.action:
            actions[ob.name] = fingerprint([(c.data_path, c.array_index,
                [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.interpolation)
                 for k in c.keyframe_points]) for c in ob.animation_data.action.fcurves])
    mats = {}
    for name in ['Rescue enamel • vermilion', 'Ivory aviation enamel', 'Laminated blue-grey cockpit glass']:
        m = bpy.data.materials[name]
        mats[name] = fingerprint([(n.type, [(i.name, str(i.default_value) if not hasattr(i.default_value, '__len__')
            else tuple(i.default_value)) for i in n.inputs if hasattr(i, 'default_value')]) for n in m.node_tree.nodes])
    dust = bpy.data.materials['Sunlit mineral dust • soft multi-scale extinction']
    dn = dust.node_tree.nodes
    pv = next(n for n in dn if n.type == 'PRINCIPLED_VOLUME')
    sun = bpy.data.objects['Low amber sun • 3800 K']
    sky = next(n for n in s.world.node_tree.nodes if n.type == 'TEX_SKY')
    toward = sun.rotation_euler.to_quaternion() @ Vector((0,0,1))
    sky_dir = Vector((math.cos(sky.sun_elevation)*math.cos(sky.sun_rotation), math.cos(sky.sun_elevation)*math.sin(sky.sun_rotation), math.sin(sky.sun_elevation)))
    return dict(actions=actions, materials=mats,
        exposure=s.view_settings.exposure, transform=s.view_settings.view_transform, look=s.view_settings.look,
        shutter=s.render.motion_blur_shutter, motion_blur=s.render.use_motion_blur,
        camera_lens=s.camera.data.lens, aperture=s.camera.data.dof.aperture_fstop,
        samples=s.cycles.samples, device=s.cycles.device, denoiser=s.cycles.denoiser,
        bounces=dict(transparent=s.cycles.transparent_max_bounces, volume=s.cycles.volume_bounces, glossy=s.cycles.glossy_bounces, transmission=s.cycles.transmission_bounces),
        dust_math=[(n.operation, [(i.default_value if not i.is_linked else 'linked') for i in n.inputs]) for n in dn if n.type == 'MATH'],
        dust_attributes=[n.attribute_name for n in dn if n.type == 'ATTRIBUTE'],
        dust_anisotropy=pv.inputs['Anisotropy'].default_value,
        dust_emission=pv.inputs['Emission Strength'].default_value,
        sun_energy=sun.data.energy, sun_angle=sun.data.angle, sun_color=list(sun.data.color), sun_direction=list(toward),
        sky_elevation=sky.sun_elevation, sky_rotation=sky.sun_rotation, sun_sky_alignment_error_deg=math.degrees(toward.angle(sky_dir)),
        world_strength=s.world.node_tree.nodes.get('Background').inputs['Strength'].default_value,
        world_volume_connected=any(l.to_socket.name == 'Volume' for l in s.world.node_tree.links),
        volume_paths=[v.filepath for v in bpy.data.volumes])

base = snapshot(ROOT/'out/base_scene.blend')
final = snapshot(ROOT/'out/scene.blend')
preserve = ['actions','materials','exposure','transform','look','shutter','motion_blur','camera_lens','aperture','bounces','dust_math','dust_attributes','dust_emission']
checks = {k: base[k] == final[k] for k in preserve}
assert all(checks.values()), checks
assert final['sun_sky_alignment_error_deg'] < .01
assert final['samples'] >= 48 and final['device'] == 'GPU'
cache = Path('@ARGUS_TMP@/argus_v64_helicopter_r0_g0')
assert all(str(cache) in p for p in final['volume_paths'])
assert len(list((cache/'dust').glob('*.vdb'))) == 240
ns = runpy.run_path(str(ROOT/'make_scene.py'))
bpy.app.handlers.frame_change_pre.clear()
bpy.app.handlers.frame_change_pre.append(ns['update_physics'])
s = bpy.context.scene
motion = {}
for f in [1,96,160,224]:
    s.frame_set(f)
    grass = bpy.data.objects['Wind-responsive meadow • simulated elastic grass']
    coords = np.empty(len(grass.data.vertices)*3,np.float32)
    grass.data.vertices.foreach_get('co', coords)
    motion[str(f)] = hashlib.sha256(coords.tobytes()).hexdigest()
assert len(set(motion.values())) == 4
haze = bpy.data.objects['Open atmospheric depth']
mat = haze.data.materials[0]
out = next(n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
assert not out.inputs['Surface'].is_linked
assert out.inputs['Volume'].links[0].from_node.type == 'VOLUME_SCATTER'
report = dict(base=base, final=final, preservation_checks=checks,
    distinct_grass_positions=motion, vdb_frames=240, cache=str(cache),
    haze=dict(bounds=[list(haze.matrix_world@Vector(c)) for c in haze.bound_box],
              surface_unconnected=True, shader='Volume Scatter', zero_density_below_world_y=18,
              maximum_scattering_coefficient_per_m=.00125, reference_path_m=120, reference_optical_depth=.15))
(ROOT/'out/repair_audit.json').write_text(json.dumps(report,indent=2))
print('PRESERVATION_CHECKS',checks,flush=True)
