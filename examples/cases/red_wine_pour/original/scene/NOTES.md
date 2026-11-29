# Ruby wine / cellar macro

Delivery is a 10-second, 24 fps, 1280×720 Cycles animation. The complete construction, two Mantaflow bakes, final scene assembly, four-worker rendering, encoding and verification are implemented in `make_scene.py`.

## Construction and simulation

- Audited the sole supplied asset, `blinds_4k.hdr`: 4096×2048, linear HDR. It is packed into the blend. No external asset libraries were used.
- Procedural glassware at metric scale: Bordeaux glass approximately 239 mm tall with a nominal 0.9 mm bowl wall, 202 mm decanter body profile, slate serving stone, aged oak table, natural cork, distant candles and reserve bottles.
- Two genuine Blender 4.5 Mantaflow liquid FLIP simulations. The main pour/bowl domain uses 144-cell resolution over a 205 mm vertical extent, approximately 1.42 mm base voxels, with 2× mesh reconstruction. The separate decanter reservoir uses 72-cell resolution with 2× reconstruction.
- Visible wine animation comes from the baked solver surfaces. Hidden geometric liquid initial conditions and inflow emitters initialize the solver; no renderable hand-animated liquid surfaces, shape keys, or animated liquid textures are used.
- Inflow shuts off after frame 180; the final 60 frames contain simulated slosh and settling. The decanter gently changes tilt and the camera makes a slow push/orbit.
- Every fluid cache is external under `$ARGUS_TMP/argus_v62_red_wine_pour_r0/`. No fluid caches were written to the workspace. The blend depends on these RAM-disk caches for playback; preserve them or rebake using the pipeline.

## Optical look development

- Crystal IOR 1.52, wine IOR 1.335 with ruby absorption, narrow warm/cool strip lights and a dedicated amber backlight.
- AgX / Medium High Contrast; 32 total bounces, 24 transmission, 16 glossy, 32 transparent, 4 volume bounces. OPTIX denoising; final rendering uses 96 samples with adaptive sampling.
- Real volumetric background air, physical depth of field, restrained shutter blur, procedural surface roughness and cork pores.
- Inspected an initial optics render, corrected framing/excessive bright reflections, then corrected an actual fluid preview that originally struck the rim. Final trajectory enters the opening cleanly. Inspected the corrected stream and combined decanter/bowl simulation before delivery rendering.
- Shadow caustic casting is enabled on the glass and liquid, with slate receiving and focused amber illumination. The visible colored caustic footprint remains more subdued than the requested vivid commercial effect.

## Known limits

- The millimeter-scale FLIP grid cannot resolve microscopic droplets, thin capillary menisci, or truly submillimeter splash sheets. Smooth face normals are explicitly applied after Mantaflow mesh generation; fine ripple shapes still reveal the limited simulation resolution in close crops.
- The decanter reservoir and receiving glass use separate solver domains, matched at the lip; this is not one globally mass-conserving vessel-to-vessel simulation. The moving decanter collision loses too much reservoir liquid during its final tilt (approximately 215 ml at frame 180 to effectively empty at frame 240), so this late transition is physically inaccurate. The receiving bowl retains approximately 91.5 ml at the end.
- Procedural wood, slate and glass lack the irregularities of scans. The cellar is an intentionally sparse studio arrangement, and the small remote candle flames are simplified geometry.
- Initial inflow starts with a primed solver volume; the opening frames include the stream completing its descent. The last quarter is a settling shot, not continuous pouring.

## Reproduction

Use the supplied Blender binary with `-b -P make_scene.py -- pipeline`. Individual stages are `build`, `bake`, `reservoir`, `finalize`, `render`, `deliver`, and `verify`. The pipeline writes all physics data to the designated RAM disk. `out/asset_audit.json` records the initial scale audit; `out/scene_audit.json` records the final scene and cache settings.

The four pre-delivery timeline checks (frames 1, 80, 160, 240 at full 1280×720) produced no inspection warnings: mean luma 25.2, contrast standard deviation 29.2, maximum highlight clipping 0.08%, maximum shadow crush 21.09%. Images and 1:1 crops were visually inspected. A final small lens widening from 52 to 50 mm protects the glass foot throughout the push-in.

Final sequence verification is recorded below.

A final evaluated-mesh audit identified flat polygon normals from Mantaflow. These were corrected with a geometry-node smooth-normal modifier after the solver mesh; all 240 frames were then rerendered from the corrected scene. This changes optical normals only, not the fluid animation.

## Final delivery verification

- Verified 240 consecutive PNG frames, each 1280×720, with no missing or unreadable images.
- ffprobe confirms H.264, yuv420p, 24 fps, 240 frames and exactly 10.000 seconds; video size 3,574,149 bytes.
- Final blend size 25,253,061 bytes. Both Mantaflow domains have 240 data/config frames and 240 surface meshes, all in the designated RAM disk.
- Final inspection: mean luma 25.4, contrast standard deviation 28.8, highlight clipping maximum 0.08%, shadow crush maximum 20.69%, sharpness metric 369.5. Warnings: [].
- Mean adjacent-frame RGB difference 0.9733; minimum 0.4340; final-quarter mean 1.1485. Frames remain distinct through the settling tail.
- Final full-resolution keyframes, the eight-frame contact sheet, and the 1:1 crop strip were visually inspected. The inspection script labels sampled preview indices rather than original frame time; the extra final contact sheet has correct source timestamps.

Completed and visually reviewed at approximately 12:04 UTC, about 50 minutes after the 11:14:50 UTC start, leaving more than 8 minutes within the strict 58-minute wall-clock budget. The corrected full render used four OPTIX GPU workers split across two GPUs and completed in approximately 5 minutes, including encoding.

## Repair & Measured Delta — current surgical upgrade

This section supersedes the earlier delivery status and cache path above. The scope is the supervisor's F1/F4 composition and supporting oak repair; the existing glass profile, optical key lights, fluid construction, and 240-frame timing are preserved.

- Audited the inherited 50-object scene, material assignments, world-space bounds, origins, collections, and packed 4096×2048 HDR. The only supplied external asset is the permitted HDR; all other objects are procedural. Results: `out/repair_asset_audit.json`.
- Jointly solved a 75 mm camera position and target with a 3-degree orbit and approximately 3.47% distance reduction. The glass now occupies 70.02–72.52% of the image height, versus 59.73–64.41% before. Sampled actual glass geometry gives approximately 58.85 pixels of foot clearance, versus 25.61 pixels at the original start and 7.30 pixels at its end. `out/camera_projection_audit.json` contains all 240 camera solves; `out/repair_measured_delta.json` compares matching keyframes.
- Extended the tabletop to 12×12 m so its edge is outside the animated view. Added staggered bottle groups and rack structure around 0.8–1.2 m behind the hero, separately recessed masonry around 1.55 m, a rear wall at 2.75 m, and a defocused foreground bottle shoulder. Kept the cork at the slate contact area. The supporting set is procedural, not scanned.
- Retained the vertical crystal softboxes and ruby backlight. Added four warm blackbody practicals (individual temperatures 2350, 2550, 2250, 2700 K), a cool rear bounce, and a warm stone wash. Physical nine-blade DOF uses f/4.5 and focuses on the inner-wall impact region. Background haze remains a true volume with multiscale noise density.
- Oak roughness now has independent unit-scale object coordinates → broad Noise (12/m, Detail 2.5) → grayscale ramp 0.28–0.52 → roughness. Grain scale stays metric when extending the table; grain bump strength is reduced from 0.28 to 0.10. This improves support and variation, but does not claim scanned growth rings or pore anatomy.
- Look development included an initial composition pass, a lower-angle/spacing refinement, and a background-light/recess refinement, with full-resolution Cycles OPTIX images. Initial cache-less images were explicitly unbaked diagnostics and are archived in `out/preview/iteration1_unbaked/`; they are not delivery frames. The clean set passes are in `out/preview/set_iteration2/`. An early real Mantaflow mesh at frame 48 was rendered and visually checked in `out/preview/early_fluid/0048.png`; it confirmed an unobstructed stream, readable ruby transmission, and preserved crystal strips.
- The inherited domain state could not safely be reset for rebaking (Mantaflow grid-cache error). Both solver scenes were reconstructed from the existing pipeline and baked afresh at the original 144/72 resolutions. All new physics data, preview mesh caches, and Blender temporary files are confined to `$ARGUS_TMP/argus_v62_red_wine_pour_r0_g0/`. The delivered blend depends on those external RAM-disk caches; they must be retained or regenerated.

A direct mesh/settings comparison confirmed identical main simulation geometry and settings (`out/physics_preservation_audit.json`).

Remaining limits are the inherited coarse liquid corrugation, the late decanter reservoir loss, the blue reflection within the bowl, and subdued colored caustics. They were outside the surgical F1/F4 repair and have not been represented as solved. Final sequence and fresh-process verification measurements follow below after rendering.

### Completed bake and fresh-process checks

- Both domains have 240 data/config frames and 240 reconstructed meshes. Main data bake: 1,252.59 s; main surface reconstruction: 226.42 s. Reservoir data: 1,005.54 s; reservoir surface reconstruction: 31.47 s. These final bakes began early, while composition look development ran.
- Fresh Blender evaluation passes across all 240 camera frames: glass height 70.02–72.52%, minimum actual foot clearance 58.85 px, bowl center x=0.62046–0.62048. The frame 1–240 distance reduction is 3.469%. The visible rim, lip perimeter, and slate bounds are recorded in `out/repair_scene_verification.json`.
- Receiving-liquid evaluated vertices at frames 1/80/160/180/210/240: 44,924 / 100,032 / 129,442 / 136,748 / 130,402 / 129,342. The same counts appear with and without the downstream normal node. Actual volume rises from 33.89 ml to 91.48 ml. This resolves the prior fresh-process eight-vertex domain-box evaluation failure in the current environment.
- Final diagnostic frames 1, 80, 160, 210 and 240 were rendered at 1280×720 and 96 samples, inspected full size and in the generated grid/crops. Metrics: mean luma 28.5, contrast 30.1, highlight clipping max 0.04%%, shadow crush max 14.9%%, sharpness 241.3, warnings none. These are not proof of physical caustics or a higher-resolution fluid solver.
- Final rendering launched at 12:43 UTC with four independent OPTIX Blender workers split across GPUs 0 and 1, each at 96 samples with denoising. AgX Medium High Contrast; 32 total / 24 transmission / 16 glossy / 32 transparent / 4 volume bounces.

### Final repaired delivery verification

- Verified all 240 consecutive PNGs (`0001.png`–`0240.png`) at 1280×720. ffprobe confirms H.264, yuv420p, 24 fps, 240 frames and exactly 10.000 seconds. Video: 3,218,376 bytes; scene: 25,622,206 bytes.
- Four-worker 96-sample Cycles OPTIX render completed in 397.50 seconds (6.63 minutes); rendering plus H.264 encoding took 399.29 seconds.
- Full-sequence lookdev metrics: mean luma 28.6, contrast standard deviation 30.3, sharpness 257.6, maximum highlight clipping 0.05%, maximum shadow crush 15.0%, no warnings. Quartile motion: [1.827, 2.083, 2.345, 2.361]. Mean adjacent RGB difference 0.8753; minimum 0.5797; final-quarter mean 1.1983.
- Visually reviewed the final sequence grid, 1:1 liquid crops, full-size frame 80, and final diagnostic start/middle/end images. The larger hero, fully contained foot, layered cellar background, restrained foreground shoulder, ruby stream, and crystal strips remain readable. No exposed tabletop edge crosses the shot.
- Final deliverables finished and reviewed around 12:52 UTC, approximately 41 minutes after the 12:11:11 UTC start, leaving about 12 minutes within the strict 53-minute budget. The final simulation bake began at approximately minute 5; experimental/set preview work was concluded by approximately minute 13. All physics storage totals about 2.4 GiB in the designated RAM disk; no .uni/.vdb/.bphys/.npz/fluid mesh cache files are in the workspace.
- Reproduce the entire repaired build/bake/render/encode pipeline with `blender -b -P make_scene.py -- pipeline`; `repair` reapplies the composition to the supplied base scene. Keep the designated RAM-disk caches for immediate playback of the delivered scene.
