# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F1 — the large tabletop lacks convincing directional wood reflectance; regular color stripes and extra pore noise cannot supply it.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Keep the tabletop collision surface, domino transforms, baked physics, teal lacquer, red accents, white pips, contact shadows, camera timing, and complete delivery unchanged. Do not introduce physical tabletop displacement.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~45 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: distorted-fiber-walnut-reflectance
kind: method
fixes: F1 — the large tabletop lacks convincing directional wood reflectance; regular color stripes and extra pore noise cannot supply it.
when: At t=0 WOOD_TEXTURE_SOURCE remains the sinusoidal, fixed-brown generator and the physical table already supports the successful chain. Use this card only if the diagnostic confirms missing or incoherent grain-directed reflection.
preserve: Keep the tabletop collision surface, domino transforms, baked physics, teal lacquer, red accents, white pips, contact shadows, camera timing, and complete delivery unchanged. Do not introduce physical tabletop displacement.
do:
- Diagnose before editing: render frames 1, 120, and 240 with the original material, constant albedo with existing normal/roughness, and original albedo with constant normal/roughness. Use material.copy() and restore original slots afterward. At one frozen frame, orbit a diagnostic AREA emitter around the table. Persistent stripes in constant-albedo renders implicate shading channels; invariant highlights during the orbit implicate missing directional reflectance. Do not repeat the rejected pore-map-only remedy.
- Replace the independent ring/noise layers in WOOD_TEXTURE_SOURCE with one smooth wood deformation W(p), evaluated in table-local metres. Define virtual growth radius from W(p), and derive the fiber vector from the same deformation: for a virtual longitudinal axis e, use normalize(inverse(J_W) @ e), where J_W is the spatial Jacobian. Compute J_W analytically or by central differences. Starting guesses: growth intervals 0.003–0.006 m, distortion wavelengths 0.08–0.40 m, amplitudes 0.005–0.020 m, and derivative spacing no larger than one generated texel. Vary board cut offsets through this field rather than painting separate tangent patches.
- Encode the derived signed fiber vectors as RGB in a Non-Color image. Connect ShaderNodeTexImage Color through ShaderNodeVectorMath SCALE by dimensionless 2 and ADD (-1 [starting guess],-1,-1), then ShaderNodeVectorTransform with vector_type='VECTOR', convert_from='OBJECT', convert_to='WORLD', to Principled.inputs['Tangent']. This is a surface-anisotropy approximation, not Cornell's complete wood BRDF. Connect the shared field's albedo to Base Color; start dimensionless Roughness at 0.30–0.48 and Anisotropic at 0.35–0.60. Tune using the orbiting-light test until broad reflections bend with grain without making walnut resemble brushed metal.
- Separate the wood's relief from its finish: connect a Non-Color height map to ShaderNodeBump Height, then Bump Normal to Principled Normal, leaving Coat Normal unconnected initially. The Bump documentation explicitly demonstrates relief beneath a smooth glossy overlayer. Starting guesses: Distance 0.00004–0.00012 m, dimensionless Strength 0.25–0.50, Coat Weight 0.30–0.50, and Coat Roughness 0.18–0.28. Place pores according to growth phase; keep pore contrast subordinate to the broad grain figure and do not turn each dark ring into a trench.
- [starting guess] Resolve the actual camera footprint instead of adding invisible microdetail. For visible surface width L metres spanning P pixels, require structural-map texel pitch no larger than L/(2P), a guessed two-texel-per-pixel sampling target. Use tiled/procedural evaluation when full-table maps cannot meet that pitch. Start broad directional figure wavelengths at 0.05–0.20 m, driven only by W(p); retain restrained chocolate-brown variation rather than exaggerated curly-maple bands. Compare old/new renders at the unchanged final camera before increasing pore detail.
check: Run lookdev_inspect.py on matched 1280x720 frames 1, 120, and 240, plus 1:1 tabletop crops and the frozen-camera emitter orbit. Starting gate: a coherent reflection change affects at least 20% of visible table pixels, repeated equal-width striping disappears, and no new swimming/aliasing appears. Reject brushed-metal appearance, exaggerated maple-like figure, altered contact shadows, or any changed rigid-body matrices. A sharper texture alone does not pass.
sources: https://www.cs.cornell.edu/projects/wood/supplemental.html, https://www.cs.cornell.edu/projects/wood/, https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html, https://docs.blender.org/manual/en/4.5/render/shader_nodes/vector/bump.html
evidence (verbatim, per step):
- step 1: "Rendered curly maple with orbiting light source" (https://www.cs.cornell.edu/projects/wood/supplemental.html)
- step 2: "The fiber directions required for anisotropic specular figure follow naturally from the distortions." (https://www.cs.cornell.edu/projects/wood/)
- step 3: "Higher values give elongated highlights along the tangent direction;" (https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html)
- step 4: "The above node setup will only bump the diffuse part of the shader,
simulating a bumpy diffuse surface coated with a smooth glossy “glaze” layer." (https://docs.blender.org/manual/en/4.5/render/shader_nodes/vector/bump.html)
