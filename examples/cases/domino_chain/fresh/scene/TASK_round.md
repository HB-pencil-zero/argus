# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F4 - Flat white pips across prominent domino faces and a ring-like, uniformly pristine cup expose procedural asset construction.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Preserve rigid-body collision boxes, body origins, dimensions, masses, baked collapse, teal/red colors, restrained exposure, cup-mouth clearance, and independent endpoint collision proxies. Do not modify walnut_material() or duplicate the existing reflection-design skill.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~45 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: delivery-visible-manufactured-hero-geometry
kind: method
fixes: F4 - Flat white pips across prominent domino faces and a ring-like, uniformly pristine cup expose procedural asset construction.
when: In-focus domino faces occupy substantial tracking-frame area and the cup dominates the endpoint. Inspect add_art() first because its omitted geometry may already contain recesses. Prioritize domino faces; do not spend the gate on details invisible at 1280x720.
preserve: Preserve rigid-body collision boxes, body origins, dimensions, masses, baked collapse, teal/red colors, restrained exposure, cup-mouth clearance, and independent endpoint collision proxies. Do not modify walnut_material() or duplicate the existing reflection-design skill.
do:
- [starting guess] Diagnose geometry versus shading at actual hero distance. Render a representative face and endpoint with production lighting, then temporarily disable DOF and use a grazing area light. Inspect pip cross-sections in add_art(): if white surfaces are flush, rebuild; if cavities exist and read under grazing light, retain them and adjust inset/rim readability rather than adding duplicate cuts. Compare full 1280x720 images, not enlarged isolated crops. Require the upgrade to register across multiple prominent faces and the cup silhouette, not just a tiny highlight.
- Make genuine subtractive pip cavities on reusable visual templates, separate from the existing BOX rigid bodies. Create sphere/dome cutters and mod=visual.modifiers.new('Engraved pips','BOOLEAN'); mod.operation='DIFFERENCE'; mod.solver='EXACT'; mod.object=cutters. Apply once per pip-pattern template, then share mesh data among matching dominoes. Starting dimension guesses: pip diameter 0.06–0.08 times H and cavity depth 0.12–0.22 times pip diameter. Ensure cutters intersect the face rather than merely touching it. Tune from actual camera renders until multiple recess rims show depth and occlusion without changing the outer collision dimensions.
- [starting guess] Place off-white inset surfaces below the cavity mouths, leaving the lacquer rim exposed. Starting guesses: floor setback 0.08–0.14 times pip diameter, lip rounding 0.03–0.05 times pip diameter, and enamel Roughness 0.20–0.32, dimensionless. Build visual template geometry in each rigid body's local coordinates; set visual.parent=domino and visual.matrix_basis=Matrix.Identity(4), with no rigid body on the visual child. Hide the proxy's rendering only after verifying all intended visual materials and dimensions are reproduced. Share mesh data by pattern/palette and test evaluated falling frames for doubled transforms or detached pips.
- Replace the cup's conspicuous ring-like handle and thin-looking opening with a continuous manufactured shell. Use a support-looped tapered open mesh with cup.modifiers.new('Ceramic wall','SOLIDIFY') and a SUBSURF modifier; form handle roots as connected extrusions and bridge edge loops rather than a detached torus. Starting guesses relative to outer cup radius R: wall thickness 0.06–0.10 times R, handle projection 0.6–0.9 times R, flattened handle section 0.18 by 0.27 times R, and subdivision levels/render_levels=2. Preserve mouth position and clearance, and keep the collision proxy independent. Compose the handle mostly in profile while retaining naturally shaded attachment roots.
- Replace the cup/pip use of generic noise_finish(), not the domino palette or existing lacquer design. Connect ShaderNodeTexCoord.Object -> ShaderNodeVectorMath(SCALE) -> ShaderNodeTexNoise.Vector; Noise.Fac -> ShaderNodeMapRange.Value -> Principled BSDF.Roughness. Use an unscaled metre-space coordinate reference. Starting ceramic feature-length guesses: fine finish 0.02–0.04 times R and broad glaze variation 0.5–1.0 times R; set coordinate multiplier to 1/feature_length and Noise Scale=1, noting that Noise is not a calibrated cycles-per-metre pattern. Initial dimensionless settings: Detail=2, roughness range 0.14–0.24, Coat Weight 0.15–0.30, Coat Roughness 0.06–0.12. Keep variation primarily in reflectance, not strong isotropic normal grit, and bypass noise_finish()'s roughness override for these materials.
check: Use lookdev_inspect.py on sharp and production-DOF 1280x720 representative tracking and endpoint frames. Starting gate: several in-focus dominoes show recessed white floors with readable rims, the cup visibly has wall thickness and continuous handle roots, and no child artwork floats or lags during leaning. Compare complete old/new frames; reject changes visible only when zoomed. Check endpoint proxy clearance and repeat material-continuity/popping verification before full rendering.
sources: https://www.katsbits.com/codex/boolean-text-curves/, https://docs.blender.org/api/4.5/bpy.types.BooleanModifier.html, https://www.b3d101.org/en/2.8/Learn/Blender2.8/cup.html, https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html
evidence (verbatim, per step):
- step 2: "For Boolean to work properly at least two objects are needed; a target and an operator ." (https://www.katsbits.com/codex/boolean-text-curves/)
- step 4: "Let’s make the cup thicker. We will use a solidify modifier for this." (https://www.b3d101.org/en/2.8/Learn/Blender2.8/cup.html)
- step 5: "Roughness Specifies microfacet roughness of the surface for specular reflection and transmission." (https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html)


### Reference Notes From Winning Sibling Gate
ake_scene.py -- deliver --samples 192. The repair mode operates on the supplied saved scene and retains its baked physics.
- The full sequence launched approximately 13.6 minutes into the 60-minute budget, after two targeted refinement passes. Delivery and validation completed with more than 30 minutes of budget remaining.
- See out/final_scene_audit.json, out/preservation_report.json, out/geometry_report.json, out/delivery_verification.json, and out/preview/repair_comparison.jpg for measurements and complete old/new comparisons.

## Remaining limits

Shallow-focus photography keeps foreground and background pieces soft. The general sharpness warning can remain even where the focused engraved faces are legible. The cup interior retains a subtle base-transition reflection. The tabletop and camera choreography retain the base treatment, including the generous empty-table areas described in the broader teacher diagnosis. This repair targets the manufactured domino faces and receiving cup.
