# Porcelain / impact study

A 10-second, 24 fps product-destruction shot, delivered as 240 numbered 1280 × 720 PNGs, a Cycles scene, and H.264 MP4. Final verification measurements are recorded in `out/validation.json` and `out/preview/final_inspection.json`.

## Scene and simulation

- Procedural hollow porcelain vase: 0.64 m high, maximum diameter 0.436 m, nominal ceramic wall thickness 0.005 m. Walnut pedestal: 0.68 × 0.66 × 0.85 m. The supplied `blinds_4k.hdr` was audited as 4096 × 2048 float RGB and packed into the final scene; no other external assets were read.
- 285 irregular curved Voronoi cells, with denser fracture around the foot and lip. Every cell has a cobalt-patterned glazed exterior, a white glazed interior, and separate rough, unglazed ceramic fracture faces. Surface tessellation and analytical normals preserve the assembled silhouette.
- The intact vase tips and falls under Bullet rigid-body dynamics. Its incoming trajectory drives the assembled cells until initial floor contact; the cells then become dynamic bodies, collide, bounce, slide, and settle. The incoming motion is inherited through Blender's animated-to-dynamic rigid-body transition. Twelve physics substeps per frame and 35 solver iterations were used.
- Raw simulation contact is frame 59 at a 0.34 world time scale. A continuous presentation retime puts contact at approximately frame 88 and slows the contact/scatter interval. Fragment flight was **not hand animated**. All 240 source poses per fragment were sampled from Bullet and embedded as transform animation for deterministic parallel rendering.
- `out/physics_source.blend` preserves the active rigid-body setup before the shard bake. `out/scene.blend` contains the embedded simulation result, packed images, camera, materials, and rendering setup. The render scene does not depend on external physics caches.
- Actual simulation trajectory intermediates are under `$ARGUS_TMP/argus_v62_vase_shatter_r0/`. No fluid, VDB, UNI, BPHYS, NPZ, or large temporary physics cache was written to the shared workspace.

## Look development and rendering

- Floor-level dolly, off-center vase, foreground architectural pier, receding gallery arcade, warm museum key lights, cool rim/ambient light, subtle depth of field, and motion blur.
- AgX Medium High Contrast; 32 transparent bounces, 6 glossy, 8 transmission and 2 volume bounces. Glazed ceramic, walnut grain, irregular calcite veins, fine floor joints, and contact reflections.
- Real 3D procedural volume density provides powder puffs and gallery air. Powder uses feathered spatial falloff and multi-scale noise, expands following impact, and fades completely by frame 185. This is an art-directed volumetric effect, not a fluid simulation.
- Full-resolution diagnostic frames 1, 80, 159, and 240 were inspected, followed by impact frames 100 and 120. Refinements reduced washed-out fill, improved impact timing and camera proximity, removed visible industrial HDR scenery, controlled glossy environment rays, and adjusted floor detail and denoising. High-resolution images, contact sheets and crops are in `out/preview/`.
- Four parallel OPTIX workers used the assigned `CUDA_VISIBLE_DEVICES=1`. Frames use 48–64 Cycles samples, OPTIX denoising, plus an explicit compositor denoise pass. Late-frame volume sampling was optimized after measuring its render cost. The full render launched approximately 24.5 minutes into the round, later than the requested 35% preview cutoff; that planning target was missed.

## Reproduction

`$ARGUS_BLENDER -b --factory-startup -P make_scene.py -- all`

`make_scene.py` embeds pattern generation, geometry/material construction, the actual rigid-body simulation, presentation retime, final look-development edits, render-worker orchestration and FFmpeg encoding. `-- build` rebuilds the scene only. Existing saved scenes can render ranges with `-- render out/frames 1 240`.

## Remaining limitations

- Fracture is a pre-partitioned shell released at first contact, not a stress-propagation or crack-growth solver. Convex collision hulls approximate the thin curved cells; some closely stacked fragments may interpenetrate slightly.
- The shell uses many relatively small fragments. Larger surviving neck/body sections would produce a stronger hierarchy of debris shapes.
- Some fine grain remains in broad glossy floor highlights, and the hall is deliberately sparse and procedural. The blue decoration is generated botanical brushwork, not a scanned antique ceramic surface.
- The final seconds emphasize the settling debris and continuing dolly; most fragments have come to rest by then. There is no audio track.

## Final verified measurements

- All 240 PNGs decode at 1280 × 720; all 240 SHA-256 frame hashes are unique.
- FFprobe confirms H.264, yuv420p, 24/1 fps, 240 decoded frames, and exactly 10.000 seconds. MP4 size: 3,431,594 bytes. Final Blender scene: 78,665,675 bytes.
- Final full-sequence inspection: mean luma 123.7, contrast standard deviation 46.7, sharpness metric 135.9, 0.00% reported highlight clipping and shadow crush, and no automated warnings. The four temporal motion measurements are 4.834, 9.723, 7.794, and 5.189. The final grid and 1:1 crop strip were visually inspected.
- Saved-scene audit confirms 285 animated fragments, both external image assets packed, GPU Cycles, AgX Medium High Contrast, and 32 transparent bounces. The lowest final ceramic vertex is 0.590 mm above the collision floor. Mean displacement over the last 24 raw simulation samples is 0.273 mm; maximum is 4.291 mm.
- Delivery and final verification completed by approximately 01:35 UTC, about 52 minutes into the 58-minute round, leaving more than five minutes before the hard deadline.


## Repair & Measured Delta

This section records the current surgical repair. Earlier sections describe the supplied baseline.

### Fracture and preserved construction

- The analytical `surf()` profile, 0.64 m height, 5 mm wall, original cobalt image coordinates, glazed exterior and interior, unglazed cut-face assignments, pedestal and floor geometry, incoming Bullet toppling trajectory, and presentation retime are carried through the repaired pipeline.
- Spatially varied Voronoi density defines 73 anatomical and impact regions. Balanced convex subdivision produces 479 simulation components, compared with the baseline's 285 individually released cells. The assembly uses 1,310 shared-boundary FIXED constraints. Selected body and neck sections contain 128 unbreakable internal bonds. Other bonds break under solver impulses using shared-area-weighted calibration guesses.
- The constrained assembly becomes dynamic at raw frame 54, five raw samples before the baseline's first floor-contact sample at 59. Bond failure follows local simulation impulses. Subsequent bounce, rotation, rolling, and sliding are sampled from Bullet.
- Mass follows closed ceramic mesh volume and sums to the intended 2.8 kg model mass. Effective density is approximately 850 kg/m³. This mass normalization is below typical solid porcelain density. Collision friction spans 0.42–0.54, restitution spans 0.10–0.18, and margin is 0.15 mm.
- Conservative convex colliders use a 0.97 geometric scale. The live physics source restores the full visible shell with a presentation modifier. The final mesh contains 174,080 cut-face polygons with deterministic original-space relief up to 0.38 mm, sampled at approximately 2 mm along cut boundaries and tapered through the wall thickness. Cut faces use roughness 0.8 and zero coat weight.
- A constant 0.7 mm upward presentation offset compensates the measured 0.44 mm penetration caused by the conservative collider representation. All embedded position samples receive the same offset. The measured final ceramic clearance is 0.260 mm. This correction is an explicit presentation choice.

### Controls, resolution, and continuity

- The supplied release setup was tested with floor and pedestal colliders removed. Its mass-weighted translational kinetic energy showed no excess above the gravity-adjusted expectation, although disconnected cells separated. A first grid-subdivision hierarchy failed the contact-free energy check and was rejected. Separate tests isolated overlapping collision hulls as the cause.
- The balanced, inset hierarchy passes the guessed 5% excess-energy control. Maximum measured excess is -3.77%, and maximum radial-distance RMS change over twelve free-fall samples is 1.60 mm. Blur-free raw frames 53, 54, and 57 were visually inspected. The energy measurement covers translational kinetic energy. Rotational kinetic energy was not separately integrated.
- Feature travel selects 35 substeps per raw frame from a 4.8 m/s speed bound, 5 mm feature, 0.4 travel fraction, and a 0.01417 s raw frame timestep. The delivered bake doubles this to 70 substeps with 60 solver iterations and includes all 240 raw samples. The comparison run covers raw frames 1–90, including activation, contact, and early dispersion.
- Between 35 and 70 substeps, mean positional difference is 0.386 mm at activation and 2.77 mm at first contact. It grows to 181 mm at raw frame 84. Postcontact trajectories and fracture ordering remain resolution-sensitive. Numerical fracture convergence is not established.
- The original piecewise simulation-to-presentation mapping places impact near delivery frame 88. A Blender 4.5 action-slot binding defect in the bulk transform embedding was caught in presentation previews and corrected in the saved scene and reusable pipeline.
- Mean component displacement across the final 24 raw samples is 10.5 mm. Some sections continue to roll or settle during the ending. The large body section can right itself through simulated contact and rolling.

### Look development and delivery

- The feedback images and diagnosis were inspected first. The specified 4096 × 2048 HDRI, texture dimensions, scene object names, bounds, origins, and collections were audited. The final scene packs both external images.
- Full-resolution diagnostic frames 1, 80, 159, and 240 were rendered and inspected. Two subsequent refinement rounds added continuous-UV glaze roughness variation, restrained calcite veining, directional stone polish variation, a closer ending view, and stronger cool specular separation. Their grids, crops, PNGs, and telemetry are under `out/preview/iteration_1` and `out/preview/iteration_2`.
- Foreground framing, the off-center porcelain hero, receding open gallery, warm key and cool rim, eroded 3D powder volume, surface contact, and bounce settings were checked. AgX Medium High Contrast, 32 transparent bounces, 8 transmission bounces, 6 glossy bounces, 2 volume bounces, depth of field, and motion blur are enabled.
- Final previews report mean luma 127.0, contrast 50.1, sharpness 109.8, 0.00% highlight clipping, 0.02% shadow crush, and no automated warnings. Three prominent curved sections are visually distinct. The projection audit counts 59 coherent region bounds above 30 pixels before occlusion, which overstates the number of separately visible pieces.
- The render used four- and six-process Cycles OPTIX pools on assigned GPU 1. Completed frames used 64 samples and resumed frames used 48 samples, with denoising. The final saved scene uses 48 samples. Volume step rate was increased from 2 to 4 to 12 for unfinished powder-heavy frames. Encoding uses H.264, yuv420p, 24 fps, and ten seconds.
- The final validated bake resumed at approximately 18.7 minutes. Full-sequence rendering launched at approximately 38.2 minutes. The requested 21-minute full-render-launch target was missed because the rejected hull-overlap bake and embedding correction required validation. The five-minute completion reserve target was also missed. Final delivery and notes were completed within the 60-minute hard limit, with approximately one minute remaining.
- Physics trajectories and temporary bake data use `$ARGUS_TMP/argus_v64_vase_shatter_r0_g2`. No fluid, VDB, UNI, BPHYS, or NPZ cache was written to the shared workspace.

### Remaining gaps

- Bond thresholds are art-directed solver calibration guesses. Postcontact fracture ordering remains sensitive to temporal resolution.
- Some hairline component boundaries can be seen near the preimpact shoulder. Submillimetric fracture relief is subtle at the 720p delivery scale, and the exterior cut outline remains comparatively clean.
- The hall, floor, and decoration are procedural. Fine glossy noise and the sparse architecture still limit the film finish. The powder effect is an animated procedural 3D volume.

### Current delivery verification

- All 240 PNGs decode at 1280 × 720, and all 240 SHA-256 hashes are unique. Every frame was regenerated after the final launch.
- FFprobe confirms H.264, yuv420p, 24/1 fps, 240 decoded frames, and 10.000 seconds. The MP4 contains 5118456 bytes, and the final Blender scene contains 127143515 bytes.
- Full-sequence inspection reports mean luma 126.4, contrast 50.6, sharpness 101.2, 0.0% highlight clipping, and 0.03% shadow crush. Quartile motion is [5.311, 9.813, 8.337, 7.585]. The inspection reports no warnings. Final keyframes and the 1:1 crop strip were visually inspected.
- The low-density powder bounds are hidden from frame 175. Frames 175–185 were rerendered together after this optimization, and the video was encoded again with libx264's fast preset at CRF 17.
- The temporary neutral-background fracture inspection exposes the internal geometric relief. Its exterior contour remains comparatively straight, as recorded under remaining gaps.
- Final verification and notes were written at 08:26:11 UTC. Both packed images, active source physics, complete frame coverage, the final video, and positive final ceramic floor clearance were verified.



## Repair & Measured Delta, polished stone floor

This section records the current floor repair. Earlier repair sections describe the supplied baseline.

- Audited the feedback images, 546 scene objects, 479 fragments, floor and pedestal dimensions, and both packed 4096 × 2048 images. The vase height is 0.64 m. The collision floor is 100 × 100 × 0.16 m with its top at world Z = 0.
- Compared the original floor, its bump-disconnected variant, and a temporary uniform dielectric at roughness 0.10 on frames 1, 88, and 240. The neutral shader recovered recognizable pedestal, porcelain, and gallery reflections. Bump removal alone produced little improvement.
- Added world-XY `StonePlanar` UVs and shader-only 2 × 1 m manufactured slab divisions. This chosen size subdivides the existing 2 m joint grid. The boundary threshold is 1.28 mm on each side of a boundary, giving a nominal 2.56 mm full joint band. Per-slab cut orientation, phase, and restrained tint distinguish adjacent slabs.
- Replaced broad cloudy color with narrow graphite vein cores, pale mineral shoulders, distorted ribbon coordinates, and a subordinate cross-cut wave contribution of 0.10. A rendered 4 m emission strip measured a 0.628125 m period at Wave Scale 1. The final unwarped nominal period is 0.50 m. Distortion alters local spacing.
- Connected roughness spans 0.105–0.135, compared with 0.22–0.33 in the supplied floor. Independent microscopic polish drives the normal at 19.2 µm Bump Distance and 0.05 Strength. Metallic is 0, IOR is 1.5, Specular IOR Level is 0.5, and Coat Weight is 0. Surface displacement has no connection.
- Rendered and visually inspected three four-keyframe refinement rounds at 1280 × 720. The second round broke up overly parallel ribbons. The third softened vein contrast, broadened spacing, and clarified slab-to-slab organization. The floor treatment is visible across the foreground at delivery size. The warm key, cool depth, foreground anchor, powder volumes, contact reflections, and ray-bounce settings were inspected through the existing shot.
- Exact before/after hashes match for mesh vertex coordinates, rigid-body properties, animation curves, every object's evaluated transform across all 240 frames, camera, lights, non-floor shaders, world shader, packed images, and delivery settings. The existing embedded Bullet bake and active physics source supplied this repair's trajectories. No new physics bake was needed.
- Matched opening, impact, and settled previews measure mean luma 125.6 → 123.4, contrast standard deviation 48.9 → 46.0, and sharpness 118.0 → 134.6. In the opening reflection ROI at pixels X 350–539 and Y 550–669, mean red-minus-blue changes from −4.68 to +4.48 pixel values, consistent with the visible warm pedestal reflection.
- Frames 87–89 and 239–240 were inspected for joint aliasing and vein shimmer. Flow-aligned floor residuals around impact average 1.49 and 1.53 luma values on the 0–255 scale. A temporary 256-sample undenoised crop was inspected. Fine grain remains around broad reflected lights. The vein field still has a directional procedural character.
- Temporary scene copies and all worker TMPDIR settings use `$ARGUS_TMP/argus_v64_vase_shatter_r0_g2_g0`. This round generated no fluid, VDB, UNI, BPHYS, or NPZ bake cache.

Apply the floor repair to an existing scene with `$ARGUS_BLENDER -b out/scene.blend -t 6 -P make_scene.py -- floor 3`. The full build entry point also includes the floor repair.


### Final floor delivery verification

- Six Cycles OPTIX GPU workers regenerated all 240 frames at 48 samples with denoising on assigned GPU 1. The initial pool launched approximately 7.7 minutes into the round, before the 21-minute preview cutoff. A balanced restart distributed the remaining 147 frames after 93 valid frames had completed. Render settings and scene content matched throughout.
- Full-sequence rendering took 18.29 minutes. The requested 3–8 minute render target was missed. Powder-heavy frames and worker contention dominated the duration. Encoding used libx264, the fast preset, CRF 17, yuv420p, and faststart.
- All 240 PNGs decode at 1280 × 720, all 240 hashes are unique, and every frame was generated after the final launch. FFprobe confirms H.264, yuv420p, 24 fps, 240 decoded frames, and exactly 10.000 seconds. Scene size is 127,217,299 bytes and video size is 4,028,192 bytes.
- Final full-sequence inspection measures mean luma 123.4, contrast 47.1, sharpness 118.4, 0.00% reported highlight clipping, and 0.03% shadow crush. Quartile motion is [6.099, 10.993, 9.64, 8.564]. The tool reports no warnings. The final keyframes, grid, and 1:1 crops were visually inspected.
- Decoded MP4 keyframes match their PNG sources with PSNR values of 42.38, 41.29, 41.13, and 40.55 dB. Final ceramic clearance is 0.260 mm above the collision floor.
- Final verification completed at 2026-11-28 09:12:15 UTC. Approximately 31 minutes remain before the 60-minute hard deadline, exceeding the five-minute delivery reserve.

## Repair & Measured Delta, trajectory-envelope cinematography

This section records the current camera repair. Earlier sections describe supplied attempts.

- Inspected all four feedback files before editing. Audited the saved scene's 546 objects, collections, object origins and dimensions, 314,320 mesh vertices, and both packed 4096 × 2048 images. The supplied HDRI is the only external environment asset. The vase retains its 0.64 m analytical height and 5 mm wall. Audit data is in `out/camera_asset_audit.json`.
- Measured evaluated world-space mesh vertices at frames 1, 49, 65, 80, 88, 100, 120, 159, and 240. Camera projection used Blender's camera matrix, with extrema independently checked using `world_to_camera_view`. Baseline and final values are in `out/camera_projection_baseline.json` and `out/camera_projection_final.json`. Matching DOF-off previews distinguish coverage from focus.
- Opening product height increases from 187.8 to 361.2 pixels, a factor of 1.923. Its final normalized bounds are approximately X 0.307–0.493 and Y 0.307–0.809, placing its center at X 0.400. First-contact height at frame 88 increases from 143.2 to 205.6 pixels, a factor of 1.436. Cobalt ornament and principal fracture faces were inspected at delivery resolution and in pixel-preserving crops.
- The fixed lens is 60.2 mm with horizontal sensor fit. The 50% opening-height formula gives an initial distance of 3.805 m. Actual projected vertices refine the opening horizontal distance to 3.90 m and the impact-envelope distance to approximately 4.20 m. Camera height is 0.42 m. The refined dolly travels 0.915 m during frames 36–80, with a smooth downward pan during frames 45–80. These are deliberate refinements of the card's starting guesses.
- The camera completes its transition eight frames before frame-88 contact and holds through all subsequent breakup and settling. Conservative evaluated shard bounds were projected at every frame. The minimum image-edge margin is 0.125, including small late chips that the supplied camera cropped. `out/camera_all_frame_envelope.json` retains the complete test. Adjacent contact frames have exactly constant camera and focus transforms.
- `ShotFocus` begins on a decorated surface vertex from the actual evaluated vase, follows its simulation-derived motion, and hands off during frames 60–80 to the measured central contact patch. A full-resolution f/2.83, f/4, and f/5.66 bracket was inspected. The final f/5.66 choice improves settled-face crop sharpness from 667.3 to 777.1 relative to f/2.83 while retaining background separation. This metric is a local Laplacian measurement, with no claim of optical resolution calibration. Nine aperture blades are enabled.
- Added one static camera-visible foreground return using the existing walnut-panel material. It lies near the camera, outside the swept debris, with its opening right edge solved to exactly 0.070 normalized image width. It contributes only to camera rays. An initial bounding-box solve positioned its visible section outside the image and was corrected in the second refinement. The original architectural elements retain their transforms.
- Full-resolution initial previews and two targeted refinement rounds were inspected. The final opening, fall, breakup, and settling views retain the support edge, receding hall, warm/cool light separation, powder volume, contact reflections, motion blur, AgX Medium High Contrast, 32 transparent bounces, 8 transmission bounces, 6 glossy bounces, and 2 volume bounces. Full-size sheets and 1:1 detail comparisons are under `out/preview/`.
- Exact preservation hashes pass for every existing non-camera object's evaluated transform on all 240 frames, mesh vertices, rigid-body properties, non-camera animation, every material, lights, world shader, packed images, and delivery settings. The supplied embedded Bullet bake and active physics source provide the unchanged fracture ordering and impact timing. Final ceramic clearance remains 0.260 mm. Reapplying camera revision 3 gives identical camera and focus transforms on all 240 frames.
- The six-worker full-sequence OPTIX render launched at 10:08:21 UTC, approximately 11.4 minutes into the 60-minute round and before the 21-minute preview cutoff. Workers retain 48 samples and denoising. Temporary evaluated envelope data, baseline scene copy, and reapplication scene use `$ARGUS_TMP/argus_v64_vase_shatter_r1_m1`. This repair uses the verified embedded physics bake.

The revision can be reapplied with `$ARGUS_BLENDER -b out/scene.blend -t 6 -P make_scene.py -- camera 3`. The existing build and all entries apply the camera revision after physics and material stages. `camera_jobs.py final` launches six interleaved OPTIX render workers and invokes delivery verification and H.264 encoding.

### Remaining camera-repair gaps

The initial pose still has the supplied precarious support and thin visible separation. The camera now shows it more clearly. The large upright bowl-like remnant, procedural hall and floor, subtle fracture relief, and resolution-sensitive physics are retained characteristics of the supplied simulation and materials. The ending holds a wider complete-debris envelope, making the main remnant smaller than the supplied ending close-up. Fine reflected-light grain and foreground-chip softness remain visible in some frames.


## Repair & Measured Delta, gallery construction hierarchy

This section records the current gallery repair. Earlier sections describe supplied attempts.

- Inspected the diagnosis, hero image, sheet and detail before editing. Audited 548 scene objects, object origins, mesh bounds, collections, material assignments and both packed 4096 × 2048 images. The supplied HDRI is the sole external environment asset. The vase measures 0.64 m high with a 5 mm shell.
- Opening and settled diagnostic renders used uniform neutral architecture at roughness 0.45 with DOF disabled. Their repeated piers, lintels and blank termination justified construction changes. Architectural corner projections were sampled with `world_to_camera_view` at frames 1, 80, 100, 159 and 240.
- Replaced the camera-visible repeated mid/deep piers and lintels with two broad recessed wall bays, continuous walnut frames, honed stone jambs, skirting, a continuous ceiling return and an offset terminal portal with a deeper side passage. The 7.2 m hall width gives 0.864 m wall recesses and a 0.576 m ceiling return. Bay widths are 3.95 and 5.20 m. Trim widths are 4% of each bay width and trim depths are 2%. The terminal begins at Y = 14.195 m, approximately 70% of the available depth behind the swept envelope. These proportions and the material colors are artistic construction choices.
- Final material divisions use pale lime plaster at nominal roughness 0.50, satin walnut at 0.30, and blue-grey stone at 0.20. A final refinement adds restrained 70 µm plaster bump distance at 0.05 strength. The wood tint follows continuous world-space coordinates. Original porcelain, floor and pedestal shaders are preserved.
- Added a 300 W middle warm reveal source and an 80 W deeper cool source, linked through `GalleryReceivers`. The original hero key, rim, fill and world retain their exact settings. Porcelain, shards, pedestal and floor are excluded from the new receiver collection.
- Rendered five full-resolution opening, falling, breakup, secondary-motion and settled previews, followed by two targeted refinement rounds. The first refinement subdued the deeper wall and added its low stone field and walnut boundary. The second refined warm/cool separation and plaster finish. Inspected full-size PNGs, grids and 1:1 crops, then repeated the neutral DOF-off diagnostic. Foreground masking, off-center hero, recess depth, eroded powder, contact reflections, DOF, motion blur, AgX Medium High Contrast and 32 transparent / 6 glossy / 8 transmission / 2 volume bounces were checked.
- Matched five-frame preview measurements change from mean luma 120.2 to 115.8, contrast 43.6 to 48.5 and sharpness 128.9 to 135.4. Both sets report zero highlight clipping, zero shadow crush and no warnings. More than 12 mean RGB levels change across 50.7% of opening pixels and 27.3% of settled pixels. This measures combined geometry, shading, shadows and reflection changes.
- In the settled view, the middle plaster region measures mean luma 148.9 with mean RGB [168.2, 144.6, 120.2]. The deeper upper rear wall measures luma 85.5 and RGB [77.5, 87.0, 98.3]. The chosen porcelain-remnant region measures luma 163.0. The depth source remains subordinate to the hero and middle architectural plane.
- New-light isolation produces zero direct illumination across 13,577 porcelain interior pixels after an eight-pixel erosion of the object-ID mask. Boundary samples contain mixed architectural rays. Enabled/disabled fixed-sample direct passes show a 5.75% absolute Monte Carlo pixel deviation and a 2.10% signed mean change. The isolated-light result and unchanged original emitter settings provide the direct-light preservation evidence. The architecture brightens visibly in the isolated image.
- Exact preservation hashes match for all protected mesh vertices, every protected object's evaluated transform across all 240 frames, original material node trees, original lights and their linking, camera and focus transforms, world shader, packed images and delivery settings. The existing complete embedded Bullet animation supplies the fracture ordering and frame-88 impact. The active source audit records 479 active bodies, 1,310 constraints, 70 substeps, 60 solver iterations, passive pedestal and floor colliders, disk caching disabled and zero fluid domains.
- All 45 new construction objects lie outside the conservative full-sequence shard bounds. Their geometry adds no rigid bodies. Actual settled ceramic clearance is 0.260 mm above the collision floor. The conservative swept bounding boxes extend below the floor because they enclose rotated curved pieces.
- Six interleaved Cycles OPTIX workers launched at 2026-11-28 10:46:21 UTC, approximately 13.2 minutes into the round, before the 21-minute preview cutoff. They use assigned GPU 1, 48 samples and denoising. The saved scene uses the same settings.
- Temporary baseline scene, EXR diagnostic passes and worker TMPDIR paths use `$ARGUS_TMP/argus_v64_vase_shatter_r1_m2`. This repair reuses the embedded physical bake and generates no new fluid, VDB, UNI, BPHYS or NPZ cache.

### Remaining gallery-repair gaps

The gallery is procedural and uses restrained broad material divisions. Fine grain persists around reflected lights, and the side passage occupies a narrow area of the frame. The supplied initial support gap, upright bowl-like remnant, subtle fracture relief and resolution-sensitive fracture ordering remain visible characteristics of the preserved physical shot.

Apply the repair to the supplied scene with `$ARGUS_BLENDER -b out/scene.blend -t 6 -P make_scene.py -- gallery 3`. The `build` and `all` entry points include the gallery repair after physics, material and camera stages. `gallery_jobs.py final` regenerates the complete sequence and runs H.264 delivery verification.


### Final gallery delivery verification

- Six Cycles OPTIX workers regenerated all 240 numbered PNGs at 48 samples with denoising. Rendering took 12.90 minutes, exceeding the requested 3–8-minute target. Powder-heavy frames dominated the duration.
- Every PNG decodes at 1280 × 720, all 240 hashes are unique, and every frame was written after the final launch. FFprobe confirms H.264, yuv420p, 24/1 fps, 240 decoded frames and exactly 10.000 seconds. The scene contains 128,006,689 bytes and the video 2,295,821 bytes. Encoding used libx264, the fast preset, CRF 17 and faststart.
- Full-sequence inspection reports mean luma 113.4, contrast 49.1, sharpness 135.6, 0.01% highlight clipping and 0.00% shadow crush. Quartile motion is [14.668, 11.444, 5.199, 4.924]. The tool reports no warnings. The final opening, fall, powder/breakup and settled PNGs, full-sequence grid and 1:1 crop strip were visually inspected.
- Decoded video keyframes match their PNG sources at PSNR values of 42.24, 42.13, 41.96, 41.65 dB. The active physics source passes its original file SHA-256 check. Geometry, preservation, light-linking, image deltas and video measurements are recorded in `out/gallery_geometry_validation.json`, `out/gallery_preservation.json`, `out/gallery_light_linking.json`, `out/gallery_measured_delta.json` and `out/gallery_video_quality.json`.
- Delivery verification and notes completed at 2026-11-28 11:01:41 UTC, approximately 28.6 minutes into the round, leaving 31.4 minutes before the 60-minute hard deadline.
