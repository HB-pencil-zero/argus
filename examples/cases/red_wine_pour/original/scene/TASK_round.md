# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F1 — Exposed tabletop boundary, excessive empty stage, and cramped foot; F4 — Reduce dominance of the visibly procedural oak while improving its broad roughness variation.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Keep the Bordeaux silhouette, thin stem, complete glass foot, existing vertical softbox reflections, ruby backlighting, simulation coordinates, 240-frame timing, and subtle continuous camera movement. Preserve useful foreground contact masking.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~38 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: hero-scale-composition-with-layered-cellar-depth
kind: method
fixes: F1 — Exposed tabletop boundary, excessive empty stage, and cramped foot; F4 — Reduce dominance of the visibly procedural oak while improving its broad roughness variation.
when: At t=0, the existing glass and decanter proportions are credible, but the tabletop boundary remains visible and the interaction occupies too little of the frame. Apply to camera and set dressing without moving baked simulation objects.
preserve: Keep the Bordeaux silhouette, thin stem, complete glass foot, existing vertical softbox reflections, ruby backlighting, simulation coordinates, 240-frame timing, and subtle continuous camera movement. Preserve useful foreground contact masking.
do:
- Replace the isolated 52-to-50 mm lens correction with a jointly solved camera position and target. Start with camera.data.lens=65–85 mm and move the camera to fit the complete glass at 68–78% of image height. Aim using camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler(). Put the bowl near normalized x=0.58–0.65, with the decanter entering from the opposing upper side. Frame the lip-to-wall trajectory prominently while retaining at least 35 pixels below the foot.
- Use bpy_extras.object_utils.world_to_camera_view(scene,camera,world_point) to project sampled foot-rim, bowl-rim, decanter-lip, and slate-boundary points at every frame. Require the foot to remain inside x=0.04–0.96 and y=0.05–0.95. Keyframe a 3–5% distance reduction and 2–4 degree orbit across frames 1–240; adjust camera target and position together until those constraints hold throughout the move.
- Extend the tabletop beyond the entire animated frustum, then hide its distant transition behind genuinely separated cellar forms: an irregular rack plane 0.5–0.9 m behind the glass, a recessed arch or oak pier at 1.2–1.8 m, and a dark rear wall at 2–3 m. These are starting distances for a roughly 0.25 m glass. Stagger bottle groups instead of repeating a single row, and add one defocused foreground bottle shoulder occupying 5–10% of an outer corner without covering the foot or stream. The background should contain broad overlapping silhouettes, not a continuous blue-black horizontal strip.
- Set camera.data.dof.use_dof=True, focus_object to an empty at the inner-wall impact region, aperture_fstop=4–5.6, and aperture_blades=9. Check both the impact and front bowl remain legible before opening the aperture further. Place three to five irregularly spaced warm emitters at the rear depth layers; connect ShaderNodeBlackbody at 2200–2800 K to ShaderNodeEmission.Color, then Emission to Material Output.Surface. Adjust their size to yield approximately 10–30 pixel bokeh, avoiding a repeated string of identical circles.
- On the remaining visible oak, replace fixed roughness with an independent broad-scale branch: Texture Coordinate.Object referencing a unit-scale empty -> Noise Texture with Scale=8–20 and Detail=2–3 -> Color Ramp with grayscale stops 0.28 and 0.52 -> Principled BSDF.Roughness. Keep the existing grain initially, but reduce its bump if it competes with the glass. This is a broad supporting correction, not a claim to have solved the full growth-ring and pore material.
check: Render frames 1, 80, 160, 210, and 240 at 1280×720 and run the available lookdev_inspect.py using its documented interface. Compare matching before/after frames: the glass should occupy 68–78% of image height, foot clearance must exceed 35 pixels, and no exposed straight tabletop boundary should cross the frame. Inspect full-size images for three distinguishable depth layers, an unobstructed stream, readable vertical crystal strips, and a visibly larger fluid interaction. Project the clearance points across all 240 frames before committing to the sequence.
sources: https://docs.blender.org/api/4.5/bpy_extras.object_utils.html, https://docs.blender.org/api/4.5/bpy.types.CameraDOFSettings.html, https://github.com/josemarinfarina/SciBlend-Compositor
