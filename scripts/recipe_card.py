"""blender -b BEST/out/scene.blend -P recipe_card.py -- OUT.json TASK
Turn the accepted scene's measured simulation / material parameters into one library card
("verified recipe"), so a fast rebuild starts from numbers that already worked instead of guessing them."""
import bpy, json, sys
out, task = sys.argv[sys.argv.index('--') + 1:][:2]
sc = bpy.context.scene
r3 = lambda v: [round(x, 3) for x in v]
steps = [f"Timeline: frames {sc.frame_start}-{sc.frame_end} at {sc.render.fps} fps, render {sc.render.resolution_x}x{sc.render.resolution_y}; "
         "keep real-time speed (Mantaflow time_scale 1.0; never slow motion)."]
if sc.camera:
    c = sc.camera
    steps.append(f"Camera '{c.name}': location {r3(c.matrix_world.translation)}, lens {round(c.data.lens, 1)} mm"
                 + (f", DOF focus {round(c.data.dof.focus_distance, 2)} m f/{round(c.data.dof.aperture_fstop, 1)}" if c.data.dof.use_dof else "") + ".")
rbs, n_anim = {}, 0
for o in bpy.data.objects:
    for m in o.modifiers:
        if m.type == 'FLUID' and m.fluid_type == 'DOMAIN':
            s = m.domain_settings
            steps.append(f"Fluid DOMAIN '{o.name}' ({s.domain_type}): size {r3(o.dimensions)} m, resolution_max {s.resolution_max}, "
                         f"cache frames {s.cache_frame_start}-{s.cache_frame_end}"
                         + (f", flip_ratio {round(s.flip_ratio, 2)}, use_mesh {s.use_mesh}, mesh_scale {s.mesh_scale}, particle_radius {round(s.particle_radius, 2)}" if s.domain_type == 'LIQUID' else
                            f", vorticity {round(s.vorticity, 2)}, burning_rate {round(s.burning_rate, 2)}, flame_smoke {round(s.flame_smoke, 2)}, flame_max_temp {round(s.flame_max_temp, 2)}, use_noise {s.use_noise}") + ".")
        elif m.type == 'FLUID' and m.fluid_type == 'FLOW':
            s = m.flow_settings
            steps.append(f"Fluid FLOW '{o.name}': {s.flow_type}/{s.flow_behavior}, object size {r3(o.dimensions)} m at {r3(o.matrix_world.translation)}, "
                         f"surface_distance {round(s.surface_distance, 3)}"
                         + (f", initial velocity {r3(s.velocity_coord)} m/s" if s.use_initial_velocity else "")
                         + (f", fuel {round(s.fuel_amount, 2)}, temperature {round(s.temperature, 2)}, density {round(s.density, 2)}" if s.flow_type != 'LIQUID' else "") + ".")
        elif m.type == 'CLOTH':
            s, c = m.settings, m.collision_settings
            steps.append(f"CLOTH '{o.name}': size {r3(o.dimensions)} m, {len(o.data.vertices)} vertices, quality {s.quality}, mass {round(s.mass, 3)} kg, "
                         f"tension {round(s.tension_stiffness, 3)}, compression {round(s.compression_stiffness, 3)}, shear {round(s.shear_stiffness, 3)}, "
                         f"bending {round(s.bending_stiffness, 3)}, air_damping {round(s.air_damping, 3)}, pin group '{s.vertex_group_mass}', "
                         f"self collision {c.use_self_collision} (distance {round(c.self_distance_min, 4)}), collision distance {round(c.distance_min, 4)}, "
                         f"cache {m.point_cache.frame_start}-{m.point_cache.frame_end}.")
        elif m.type == 'COLLISION':
            steps.append(f"COLLISION '{o.name}': thickness_outer {round(o.collision.thickness_outer, 4)}, friction {round(o.collision.cloth_friction, 2)}.")
    if o.field and o.field.type != 'NONE':
        steps.append(f"Force field '{o.name}': {o.field.type} strength {round(o.field.strength, 3)}, flow {round(o.field.flow, 3)}, noise {round(o.field.noise, 3)} at {r3(o.matrix_world.translation)}.")
    if o.rigid_body:
        rb = o.rigid_body
        key = (rb.type, round(rb.mass, 3), round(rb.friction, 2), round(rb.restitution, 2), rb.collision_shape,
               round(rb.linear_damping, 3), round(rb.angular_damping, 3), tuple(round(x, 3) for x in o.dimensions))
        rbs.setdefault(key, []).append(o.name)
    if o.animation_data and o.animation_data.action and o.type != 'CAMERA' and n_anim < 8:
        n_anim += 1
        fc = o.animation_data.action.fcurves
        kf = sorted({int(k.co[0]) for f in fc for k in f.keyframe_points})
        if kf and any(f.data_path in ('location', 'rotation_euler') for f in fc):
            steps.append(f"Keyframed '{o.name}' ({', '.join(sorted({f.data_path for f in fc}))}) at frames {kf[:8]}{'...' if len(kf) > 8 else ''}.")
for key, names in sorted(rbs.items(), key=lambda kv: -len(kv[1]))[:8]:
    typ, mass, fr, bo, shp, ld, ad, dim = key
    steps.append(f"Rigid body {typ} x{len(names)} (e.g. '{names[0]}'): size {list(dim)} m, mass {mass} kg, friction {fr}, bounciness {bo}, "
                 f"shape {shp}, damping lin {ld} / ang {ad}.")
if sc.rigidbody_world:
    w = sc.rigidbody_world
    steps.append(f"Rigid body world: substeps_per_frame {w.substeps_per_frame}, solver_iterations {w.solver_iterations}, time_scale {round(w.time_scale, 3)}.")
mats = []
for mat in bpy.data.materials:
    if not (mat.use_nodes and mat.users):
        continue
    info = []
    for n in mat.node_tree.nodes:
        for k in ("Base Color", "Color", "Absorption Color", "Density", "Transmission Weight", "Emission Strength", "Roughness", "IOR",
                  "Blackbody Intensity", "Sheen Weight", "Coat Weight", "Anisotropic"):
            if n.type in ("BSDF_PRINCIPLED", "PRINCIPLED_VOLUME", "VOLUME_ABSORPTION") and k in n.inputs and not n.inputs[k].is_linked:
                v = n.inputs[k].default_value
                if k in ("Sheen Weight", "Coat Weight", "Anisotropic", "Blackbody Intensity", "Emission Strength") and not (hasattr(v, '__len__') or v):
                    continue
                info.append(f"{k} {r3(v)[:3] if hasattr(v, '__len__') else round(v, 3)}")
    if info:
        mats.append(f"Material '{mat.name}': " + ", ".join(info) + ".")
steps += mats[:12]
card = {"name": f"verified-recipe-{task.replace('_', '-')}", "kind": "recipe",
        "fixes": "Rebuilds of this exact task that guess simulation scale, stiffness, flow sources or optical values drift far from the accepted film "
                 "(e.g. cloth too small and stiff drops into a heap; a single thin inflow leaves the glass nearly empty).",
        "do": ["These are the measured parameters of the ACCEPTED film for this task (read from its scene.blend). Start from them; change a value only "
               "for a reason you can see in a render."] + steps,
        "check": "Side-by-side keyframes: the same amount of liquid / cloth size and fall / flame size as the accepted film, at real-time speed.",
        "preserve": "Real-time speed, the task's camera intent and all physics that already work.",
        "sources": ["measured from the accepted round's scene.blend"]}
json.dump([card], open(out, "w"), indent=1, ensure_ascii=False)
print("RECIPE", len(steps), "steps ->", out)
