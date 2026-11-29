# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F2 - Sparse repeated-box corridor, materially undifferentiated planes and blank termination.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Hero assets, pedestal support and collider, floor collisions, fracture simulation, blue exterior decoration, white fracture surfaces, original hero key/rim lighting and HDR, useful foreground masking, camera animation and verified output pipeline.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~45 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: camera-visible-gallery-construction-hierarchy
kind: method
fixes: F2 - Sparse repeated-box corridor, materially undifferentiated planes and blank termination.
when: At t=0, the destruction simulation works, but repeated architectural boxes and a blank hall termination occupy substantial image area. Modify only camera-visible architecture outside the full-sequence shard envelope; architectural geometry must improve without haze or increased background blur.
preserve: Hero assets, pedestal support and collider, floor collisions, fracture simulation, blue exterior decoration, white fracture surfaces, original hero key/rim lighting and HDR, useful foreground masking, camera animation and verified output pipeline.
do:
- [starting guess] Diagnose geometry versus shading before rebuilding. Temporarily assign the architecture a uniform neutral Principled material with Roughness=0.45, a dimensionless starting guess, and disable camera.data.dof.use_dof for diagnostic renders only. Inspect opening and settling frames. If the repeated-box silhouette and blank termination persist, prioritize construction; if those shapes read convincingly but the original materials fail, prioritize material divisions. Restore camera DOF and material assignments after testing. Use world_to_camera_view(scene,camera,point) to identify which architectural corners contribute to the background and floor reflections.
- Break up the dominant continuous wall and ceiling planes through actual changes in surface depth. Use the existing cube() helper to create a broad recessed terminal wall, deep side-wall reveals and a stepped ceiling return, rather than adding another row of decorative boxes. Let W be hall width and R the available depth behind the swept shard envelope, both in metres. Start recess depth at 0.12W, ceiling-return depth at 0.08W, and the terminal recess approximately 0.7R behind the envelope. These proportions are starting guesses. Give the terminal recess a side opening so its back plane is not an uninterrupted dark rectangle; keep all new geometry outside the impact stage.
- Make trim and edge elements explicitly separate the large architectural material regions. Using cube(), build continuous wood frames around recessed wall panels and stone reveals around the terminal opening; assign related elements shared materials through object.data.materials. Let B be the width of each framed panel in metres: start trim width at 0.04B and reveal depth at 0.02B. Use contrasting but restrained wood, pale wall and darker stone regions so the boundaries remain legible at 1280x720. Start their Principled Roughness values at 0.3, 0.5 and 0.2 respectively, all dimensionless artistic guesses. Avoid high-frequency glossy noise until these broad material divisions work.
- Replace uniform background illumination with a spatial warm/cool light hierarchy, keeping light intensity lower away from the hero. Reuse area() to illuminate the middle architectural reveal with a restrained warm source and the deeper recess with a cooler source; this follows the source's contrasting warm/cold lighting approach rather than claiming a specific physical opening-light prescription. Start emitter width at 0.6 times the illuminated reveal width in metres. Initial warm RGB=(1,0.85,0.7) and cool RGB=(0.8,0.9,1) are dimensionless guesses. Adjust light.data.energy in watts from test renders until the deeper architectural region is visibly dimmer than the middle region and neither competes with the hero. Keep the original vase key/rim unchanged.
- Restrict the new architectural emitters through their documented receiver collections: create receivers=bpy.data.collections.new('GalleryReceivers'), link the intended architectural objects with receivers.objects.link(obj), and assign each new light object's light_linking.receiver_collection=receivers. Keep porcelain and shard objects outside this collection. Verify with new lights enabled/disabled that the architecture changes while the hero's direct lighting remains unchanged; do not change blocker_collection or existing hero-light linking.
check: Use the available local lookdev_inspect.py workflow on 1280x720 opening, falling, impact and settled previews, including an architecture-neutral diagnostic with DOF disabled. Starting acceptance targets: broad recesses and material boundaries replace the repeated-box reading across at least 15% of image pixels; the terminal region contains discernible depth rather than a merely brighter blank plane; deeper illumination remains subordinate to the hero. Require unchanged evaluated shard transforms, support geometry and impact timing, and no new construction within the swept shard envelope. Reject any improvement dependent on haze, extra blur or washed-out porcelain.
sources: https://80.lv/articles/lighting-tutorial-creating-realistic-environment-concept-art, https://80.lv/articles/get-away-lighting-composition-in-environment-art, https://docs.blender.org/api/4.5/bpy.types.ObjectLightLinking.html
evidence (verbatim, per step):
- step 2: "Changing the elevation of your surfaces helps add interest and breaks up large and continuous surfaces." (https://80.lv/articles/lighting-tutorial-creating-realistic-environment-concept-art)
- step 3: "Adding trim or edge elements can help frame certain areas and make them more distinct from one another." (https://80.lv/articles/lighting-tutorial-creating-realistic-environment-concept-art)
- step 4: "By using different colors of light throughout the scene I achieved more depth by going from cold -> warm -> cold." (https://80.lv/articles/get-away-lighting-composition-in-environment-art)
- step 5: "Collection which defines light linking relation of this emitter" (https://docs.blender.org/api/4.5/bpy.types.ObjectLightLinking.html)


### Reference Notes From Winning Sibling Gate
6, contrast 49.6, sharpness 110.3, 0.00% highlight clipping and 0.03% shadow crush. Quartile motion measures [5.605, 11.081, 8.958, 8.303]. The inspection reports no warnings.

Full rendering launched at 09:37:56 UTC, approximately 10.91 minutes into the round. It took 11.80 minutes, exceeding the requested 3–8-minute render target because of the preserved powder-heavy frames. Delivery verification and notes completed at 09:52:48 UTC, with approximately 34.2 minutes remaining in the 60-minute hard budget.

The active source audit confirms 479 rigid bodies, 1,310 constraints, 70 substeps, 60 solver iterations, passive pedestal and floor colliders, disk caching disabled and zero fluid domains. The saved scene contains packed image assets and the complete embedded physical animation. Geometry and lighting evidence is recorded in `out/gallery_preservation.json`, `out/gallery_repaired_audit.json`, `out/gallery_light_linking.json`, `out/gallery_measured_delta.json` and `out/validation.json`.
