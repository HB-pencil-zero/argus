# Domino chain repair

## Repair & Measured Delta

The sharp side-view diagnostic proved the original physical transfer succeeds. The repair changes the late camera and focus choreography. The camera settles into a lateral three-quarter view at frame 202, holds through the strike and mouth entry, and then moves toward the mouth to reveal the resting marble. Focus follows evaluated marble positions. The endpoint aperture increases from f/7.1 to f/17.1 during the close view.

- All 357 rigid-body dominoes fall. The main terminal domino passes the 35-degree fall threshold at frame 211. Branch terminal falls remain at frames 36 and 65.
- First sampled contact and movement occur at frame 212. The center crosses the mouth plane at frame 215 and the whole marble is inside at frame 216. Contact and movement occupy the same 24 fps sample. The sharp frames show the last domino applying the impulse between stationary frame 211 and frame 212.
- Maximum pre-strike displacement is 0.150 mm, consisting of initial settling. The measurement threshold is 0.450 mm. Initial sphere-to-box clearance is 19.500 mm. Maximum measured marble speed is 0.466 m/s.
- Net marble screen displacement from frame 210 through 216 increases from 65.4 px to 533.8 px under each production camera. The baseline moving camera partially cancels the apparent travel. The revised camera stays fixed across these events.
- Full-chain comparison against the original saved bake gives 0.0 m maximum center difference and 0.0 quaternion-component difference across 240 frames. Every first-fall frame, both branch events, and the marble trajectory match exactly.
- Domino H/W/D remain 42/21/7 mm, main spacing remains 25.034 mm, domino mass remains 10 g, and friction remains 0.42. Starter, splitter widths, guide rails, marble mass of 8 g, SPHERE collision, and the open stationary MESH cup remain as audited. Solver settings remain 12 substeps, 40 iterations, and time scale 1.0. Rotation/travel keyframe counts and material animation counts are zero.

## Asset and image checks

Read the diagnosis and all three feedback images before editing. Audited actual Blender names, origins, dimensions, rigid bodies, material nodes, and packed images. The permitted blinds_4k.hdr is 4096 x 2048, Linear Rec.709. The procedural walnut images are continuous 3072-square fields. Domino pips already have real recessed geometry. The retained lacquer, warm/cool lighting, room volume, and grounded overlap preserve the base strengths.

Rendered sharp static contact/entry frames and two production-camera refinement passes at 1280 x 720. Inspected the original hero, high-resolution event PNGs, grids, and 1-to-1 crop strips. The first production revision made the strike legible but hid the settled marble. The second added the post-entry mouth reveal and a smaller endpoint aperture. Final inspection shows the strike, open guide travel, mouth crossing, and resting marble.

Final lookdev measurements are mean luminance 83.4, contrast standard deviation 32.9, saturation 116.9, sharpness 28.7 versus the feedback value 27.3, highlight clipping 0.01%, and shadow crush 1.4%. Quartile motion is [20.471, 22.882, 25.57, 22.178].

## Delivery and reproduction

Delivered out/scene.blend, all 240 numbered 1280 x 720 PNGs, and a fully decoded 10.000-second, 24 fps H.264 yuv420p video. Four independent OPTIX GPU workers render 192 samples with OPTIX denoising. Full render, encoding, and automated lookdev took 136.1 seconds. AgX Medium High Contrast, motion blur, DOF, 32 transparent bounces, 6 glossy bounces, 10 transmission bounces, and 2 volume bounces are verified. The saved scene reopens with its baked rigid-body cache and reproduces the successful endpoint.

All temporary physics trajectories and temporary-file storage use $ARGUS_TMP/case_domino_chain_r0_g1. Rigid-body disk caching is disabled. The final .blend carries the in-memory baked state. No standalone physics cache files are stored in the workspace.

Run the following commands from this folder. The first creates a fresh scene and full-chain bake. The second verifies the scene, renders four GPU ranges, encodes the film, and runs lookdev. The third audits the saved deliverable.

```bash
$ARGUS_BLENDER -b -t 6 -P make_scene.py -- build --samples 192
$ARGUS_BLENDER -b -t 6 -P make_scene.py -- deliver --samples 192
$ARGUS_BLENDER -b -t 6 -P make_scene.py -- verify
```

## Remaining gaps

The lookdev tool still reports low average sharpness across the film. The opening and middle retain their shallow macro DOF and restrained surface detail. The tabletop's broad grain and the cup's simple visual handle remain visible in close views. After entry the cup shell briefly occludes the marble before the camera reveals it in the final view. This repair addresses the diagnosed F5 transfer readability. The conditional diagnostic passed, so endpoint reconstruction and N-versus-2N solver tuning were unnecessary.

## Repair & Measured Delta — manufactured hero geometry

This round repairs F4 using the supplied scene and its embedded rigid-body bake. The audit found existing cylindrical recesses with 2.56 mm mouths and flat enamel floors. Fifteen shared visual templates now use applied EXACT sphere-difference cuts, rounded lacquer lips, and concave off-white enamel floors. Pip mouths measure 3.175 mm, a 24.0% increase. Enamel sits 0.555 mm below the face at its center and 0.119 mm below it at the edge. Lip rounding is 0.100 mm. Every visual child uses an identity local transform and inherits its original rigid body's motion.

The cup uses one connected support-looped mesh with bridged, flared handle roots, Solidify, and level-2 subdivision. Its evaluated mesh has zero nonmanifold edges. Visible wall thickness is 1.8 mm. The lower contact arc uses 0.6 mm to preserve the circular aperture and tabletop clearance. Measured mouth radius is 29.354 mm, bottom clearance is 0.148 mm, and handle projection is 16.260 mm. The rounded visual lip extends 0.163 mm beyond the original collision-mouth plane. The independent collision cup and guide proxies retain their original geometry. Ceramic and pip roughness use unscaled metre-space coordinates and calibrated feature lengths, with fine ceramic roughness spanning 0.14–0.24 and enamel spanning 0.22–0.30.

The reopened deliverable matches all original body centers and quaternion components across 240 samples with zero measured delta. Collision meshes, dimensions, origins, masses, friction, camera poses, and aperture animation match exactly. All 357 visual children remain attached in standing, leaning, strike, and resting frames. The endpoint remains strike/movement at frame 212, mouth crossing at 215, and complete entry at 216. Source AST checks confirm identical walnut_material(), original lighting/reflection construction in add_art(), and rigid-body construction.

Rendered full-resolution production and sharp grazing-light comparisons before delivery, with multiple targeted refinements to remove enamel interference and improve handle profile and root continuity. The matched four-frame sharpness metric increases from 30.8 to 35.9, or 16.6%. Mean luminance changes from 85.1 to 85.7. Inspected complete old/new frames, diagnostic grids, 1-to-1 strips, and final strike, entry, and resting views. The full-sequence report gives luminance 84.2, contrast 33.7, saturation 115.8, sharpness 30.0, clipping 0.01%, shadow crush 1.41%, and quartile motion [21.080, 23.186, 26.192, 22.979].

The first full render launched about 14.4 minutes into the round. GPU 2 became substantially slower than the other devices, so its worker was terminated and the sequence was regenerated with four OPTIX workers assigned to GPUs 0, 1, 3, and 0. The successful full render, encoding, and lookdev took 269.7 seconds at 192 samples with denoising. All 240 PNGs decode at 1280 × 720. The H.264 yuv420p video fully decodes to 240 frames at 24 fps and exactly 10.000 seconds. Final validation finished within roughly 27 minutes of the 60-minute budget.

All temporary arrays and physics storage use $ARGUS_TMP/case_domino_chain_r0_m1. Rigid-body disk caching is disabled, and the saved scene carries the baked state. The workspace contains no standalone .npz, .bphys, .vdb, or .uni caches.

Reproduce this delivery from the saved scene with the following commands.

```bash
ARGUS_RENDER_GPUS=0,1,3,0 TMPDIR=$ARGUS_TMP/case_domino_chain_r0_m1 $ARGUS_BLENDER -b -t 6 -P make_scene.py -- deliver --samples 192
TMPDIR=$ARGUS_TMP/case_domino_chain_r0_m1 $ARGUS_BLENDER -b -t 6 -P make_scene.py -- verify
```

Measurements are in out/geometry_report.json, out/preservation_report.json, out/source_preservation.json, and out/delivery_verification.json. Complete comparisons are in out/preview/comparison/full_frames.jpg.

### Remaining gaps

Shallow production DOF still softens near and distant domino faces, and the general low-sharpness warning remains. The cup retains a subtle interior base-transition reflection and a small crease at the upper handle root. The original tabletop treatment, generous opening table area, and camera choreography retain their broader diagnosed limitations.
