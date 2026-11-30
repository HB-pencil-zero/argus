# Surgical Cinema Upgrade Task (Argus v5 Gate)

This folder holds a verified base attempt at the task in TASK_original.md: its code, its outputs in out/, and its NOTES.md.
A Film/VFX Supervisor evaluated both the high-resolution renders AND the base code, and diagnosed this specific gap:

    F4 — Angular stones and manufactured log faces remain conspicuous across the central hero asset; F1 — the foreground root's cut face competes with the hearth.

## Surgical Preservation Rule (CRITICAL — DO NOT REGRESS)
Preserve camera animation, fire location, ring footprint, warm illumination, embers, surrounding contact foliage, and the existing cold background. Keep original assets in a disabled rollback collection.
FIRST inspect `teacher_feedback/diagnosis.md`, `teacher_feedback/hero_4k.jpg`, `teacher_feedback/sheet.jpg`, and `teacher_feedback/detail.jpg` before editing `make_scene.py`.
Make targeted, high-leverage surgical upgrades to apply the skill card below so the visual/physical leap is unmistakably visible in high-res keyframes WITHOUT breaking any working strength.

## Execution Discipline (Time budget: ~35 minutes)
1. Apply the skill card surgically to `make_scene.py` (do not rewrite working parts from scratch).
2. Render 3-4 diagnostic keyframes into `out/preview/`, run `$ARGUS_PYTHON lookdev_inspect.py out/preview --out out/preview`, visually inspect them against `teacher_feedback/hero_4k.jpg`, and refine once if needed so the upgrade clearly beats the base render!
3. Regenerate full `out/scene.blend`, ALL `out/frames/` (Cycles OPTIX GPU, >=48-64 samples + denoising, 4-6 parallel GPU workers), and `out/video.mp4`.
4. Append a concise "Repair & Measured Delta" section to `NOTES.md`.

## card: scan-based-hearth-silhouette-replacement
kind: method
fixes: F4 — Angular stones and manufactured log faces remain conspicuous across the central hero asset; F1 — the foreground root's cut face competes with the hearth.
when: At t=0, the existing hearth geometry remains angular at 1280×720 and occupies the central attention region. Apply before the collision rebake; use only suitable scans found in the authorized asset directory, without assuming a log scan exists.
preserve: Preserve camera animation, fire location, ring footprint, warm illumination, embers, surrounding contact foliage, and the existing cold background. Keep original assets in a disabled rollback collection.
do:
- Inventory local .blend assets using bpy.data.libraries.load(path, link=False); append selected rock, stump, or wood objects and explicitly link them into a hero collection. Replace the visible ring with 5–8 distinct rock shapes reused with varied orientation, targeting approximately 0.18–0.40 m widths after verifying scene units. Bury 15–30% of each stone's height, vary tilt by 8–25 degrees, and retain the original inner ring clearance. Reject scans whose silhouettes still resemble blocks; subdivision alone is not this repair.
- Replace the log stack with 3–5 irregular pieces approximately 0.45–0.85 m long and 0.10–0.22 m thick. Use suitable wood scans if available; otherwise construct tapered meshes with 12–20 irregular radial vertices per section, 8–14 longitudinal sections, and 10–25% radius variation. Model broken ends and longitudinal missing wedges 0.015–0.04 m deep so the improvement survives delivery resolution. Preserve fuel support and leave 0.03–0.08 m visible air channels instead of a regular stacked arrangement.
- Retain scan UVs: Image Texture color -> Principled BSDF Base Color; non-color roughness -> Roughness; non-color normal -> Normal Map -> Principled Normal. For genuinely needed hero displacement, non-color height -> ShaderNodeDisplacement Height -> Material Output Displacement, with Midlevel 0.5 and Scale 0.003–0.012 m. In Blender 4.5 use material.displacement_method='BOTH'; limit a SIMPLE SUBSURF modifier to 1–2 levels on selected hero meshes. Do not apply the repository's high subdivision defaults to an already 61-million-vertex scene.
- Assign char to actual broken outer surfaces, with roughness 0.7–0.95 and dark, nonzero albedo. Place recessed crack geometry 0.002–0.006 m below neighboring char plates; ShaderNodeBlackbody at 850–1150 K -> Principled Emission Color, with Emission Strength initially 0.3–2.0. Limit visible glowing cracks to roughly 5–15% of log surface, leaving the volumetric flames dominant. Rotate and partially bury the foreground root until its cut face projects to less than 2% of the image, retaining its natural root and foliage contact masking.
check: Render frames 1, 120, 202, and 240 at native 1280×720 and inspect them with the available lookdev_inspect.py workflow, checking its actual CLI first. Require an immediately different hearth silhouette in the full frame, irregular ends on at least three visible logs, and no repeated flat-faced stones along the front arc. Compare a fixed hearth crop: the replacement must change substantial object boundaries, not merely sharpness. Preserve the baseline absence of white clipping and ensure the root relocation exposes no bare contact seam.
sources: https://github.com/Poly-Haven/polyhavenassets, https://github.com/Poly-Haven/polyhavenassets/blob/main/operators/tex_displacement_setup.py


### Reference Notes From Winning Sibling Gate
3.211, 3.084, 3.027]. Maximum measured white clipping across all 240 PNGs is 0.00000%. Final supplied inspector: {"frames_dir": "$ARGUS_WORKSPACE/rounds/argus_v62_campfire_push_r0_m2_g0/out/frames", "frame_count": 240, "resolution": "1280x720", "grid_image": "$ARGUS_WORKSPACE/rounds/argus_v62_campfire_push_r0_m2_g0/out/preview/lookdev_4k_grid.jpg", "crop_image": "$ARGUS_WORKSPACE/rounds/argus_v62_campfire_push_r0_m2_g0/out/preview/lookdev_crop_1to1.jpg", "mean_luma": 47.1, "contrast_std": 32.5, "hsv_saturation_mean": 106.3, "laplacian_sharpness": 144.8, "max_highlight_clip_pct": 0.0, "max_shadow_crush_pct": 3.05, "quartile_motion": [8.01, 7.316, 7.341, 7.012], "warnings": []}. Final resumable six-worker pass took 791.7 s including files retained from earlier stricter sampling. Scene size 466.1 MB, video 9.6 MB. Completed at 41.31 minutes from start, with 8.69 minutes of the 50-minute hard budget remaining.
