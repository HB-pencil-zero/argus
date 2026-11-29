# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F2 — inflated body forms, stepped red/white paint boundaries, opaque cockpit and missing mechanical depth.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Keep aircraft length and rotor radius, rotor/skid clearances, contact height, animation root, rescue markings, main/tail rotor blur, camera and approved illumination.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~45 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: continuous-aircraft-shell-paint-and-glazing
kind: method
fixes: F2 — inflated body forms, stepped red/white paint boundaries, opaque cockpit and missing mechanical depth.
when: The aircraft is already animated and identifiable, but the closest hero frames expose primitive-based body construction and a simplified cockpit. Prioritize camera-visible silhouette, paint and windows over subpixel detail.
preserve: Keep aircraft length and rotor radius, rotor/skid clearances, contact height, animation root, rescue markings, main/tail rotor blur, camera and approved illumination.
do:
- [starting guess] Render the closest frame three ways using scene.frame_set() and reversible object/material changes: original materials, neutral glossy fuselage, and glazing temporarily hidden. A poor neutral-gloss silhouette implicates topology; steps visible only in the original implicate face-based paint assignment; an empty cavity after hiding glazing implicates missing interior. Restore all visibility and materials before proceeding. Save identical-camera crops so later improvements cannot be credited merely to a lighting change.
- Construct fuselage, doors and windows as separate coherent surfaces rather than one mesh attempting every feature. The helicopter breakdown explicitly recommends this separation. Implementation guesses: loft nose, cabin and tail-transition meshes from cross-section rings with mesh.from_pydata; add supporting loops around pillars and apertures, then obj.modifiers.new('BodySurface','SUBSURF') with levels=2 and render_levels=2. Determine ring spacing from projected curvature error: increase resolution until the hero silhouette changes by less than approximately one output pixel. Preserve measured overall dimensions. Model recessed doors, mast/hub structure and skid brackets before rivets; keep all assemblies under the existing aircraft root.
- Use one aircraft-attached object coordinate system for continuous paint across separate panels. Create a unit-scale Empty, parent it to the aircraft root and assign it to ShaderNodeTexCoord.object. Connect Object → ShaderNodeSeparateXYZ; construct signed distance d=z-boundary(x) with ShaderNodeMath nodes, then d → ShaderNodeMapRange → ShaderNodeMixRGB.Fac; connect the red/white mixture to Principled BSDF Base Color. The coordinate source is documented; this exact mask is an implementation guess. Start the transition width at the surface-space width of approximately one delivery pixel, measured by projecting two nearby points; tune between roughly half and one-and-a-half pixels rather than tying the boundary to polygon size. Preserve readable existing decals.
- Use Principled transmission for glazing rather than reduced alpha or dark opaque paint. Set ShaderNodeBsdfPrincipled.inputs['Transmission Weight'].default_value=1 and inputs['IOR'].default_value=1.5; connect BSDF → Material Output Surface. The documented glass IOR is 1.5. Other values are starting guesses: Roughness=0.025–0.09, neutral near-white Base Color and a SOLIDIFY shell 0.004–0.008 m thick with correct outward normals and no overlapping pane surfaces. Build seats, coaming, floor and rear bulkhead inside the actual cabin envelope, leaving visible depth behind the windshield. Inspect through the original camera under the original light; do not compensate for an empty cockpit with added illumination.
- Replace material()/finish()'s global roughness noise with shared shader groups exposing panel-specific controls. Start painted-panel Roughness at 0.22–0.38, Coat Weight at 0.2–0.45 and Coat Roughness at 0.12–0.25; these are dimensionless look-development guesses. Connect shared aircraft-space Noise Texture → Map Range → Roughness, with characteristic wavelength initially 0.1–0.4 times the panel width in metres. Add separate localized wear masks near steps, handles and exhausts, not uniform full-body scratches. Judge door recesses, intake depth and panel reflection breaks at delivery resolution; defer extra rivets until those macro features pass.
check: Use lookdev_inspect.py or an equivalent local inspection script on the closest hero frame and frames 1, 80 and 160. At 1280×720 require a continuous paint boundary across neighboring panels, visible cabin depth through a major pane, and a coherent non-inflated silhouette. Compare both whole-frame views and 1:1 aircraft crops. Verify every replacement mesh follows the original root, no new geometry intersects rotors or skids, and temporal blur and rescue identity remain intact.
sources: https://80.lv/articles/001agt-004adk-creating-a-realistic-helicopter-step-by-step, https://docs.blender.org/manual/en/4.5/render/shader_nodes/input/texture_coordinate.html, https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html, https://blender.stackexchange.com/questions/201793/how-to-rotate-a-procedural-texture-on-a-single-object
evidence (verbatim, per step):
- step 2: "The point is that you should not try to get the shape of the Helicopter and all the parts like doors, windows, etc. in one single mesh." (https://80.lv/articles/001agt-004adk-creating-a-realistic-helicopter-step-by-step)
- step 3: "Object Uses an object as a source for coordinates." (https://docs.blender.org/manual/en/4.5/render/shader_nodes/input/texture_coordinate.html)
- step 4: "The transmission component includes both
specular reflection and refraction." (https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html)
- step 5: "you can create a Node Group that contains most of your material and re-use that group within each seaptarate material" (https://blender.stackexchange.com/questions/201793/how-to-rotate-a-procedural-texture-on-a-single-object)


### Reference Notes From Winning Sibling Gate
s on these transient caches and its trusted embedded Python loader. To regenerate from the preserved local original, run the Blender stages repair_cache, aircraft1, aircraft2, aircraft3 in that order, then render; make_scene.py pipeline also includes all repair stages.

Remaining gaps: the environment, broad dust, original flight path and late empty hold were deliberately preserved for this surgical aircraft task. Pilots and cockpit equipment remain simplified at close inspection; this is an improved procedural aircraft, not a scanned production asset.

### F2 timing disclosure

This repair round began at 08:19 UTC. Full rendering started at approximately 08:52 UTC, so development and previews exceeded the requested 35% allocation. Shared-GPU contention required two render redistributions, preserving completed frames and keeping 64 samples. The requested five-minute completion reserve was not achieved. These are workflow misses; render quality settings were not reduced to conceal them.
