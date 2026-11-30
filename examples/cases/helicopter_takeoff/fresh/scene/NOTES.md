# Rescue helicopter takeoff

## Deliverables

The shot is 240 frames at 1280 × 720 and 24 fps. `out/scene.blend` contains the animated aircraft, camera, lighting, vegetation and a linked 240-frame dust volume sequence. `make_scene.py` contains the complete physics, construction, refinement, rendering and encoding pipeline. `out/video.mp4` contains the completed 10-second shot, encoded with libx264 in yuv420p.

## Construction and look development

The supplied `blinds_4k.hdr` was audited at 4096 × 2048, with scene-linear values reaching 15552. It depicts an interior kitchen and is packed in the Blender file. Outdoor lighting uses a Nishita sky, a 7-degree warm sun and a large cool area fill. The world shader attenuates glossy-ray illumination. AgX Medium High Contrast is enabled.

Geometry uses metre-scale dimensions. The main rotor radius is 5.2 m, the pad radius is 6.3 m, and the cabin loft is approximately 6.08 × 2.25 × 2.01 m. The fuselage has a continuous aircraft-coordinate paint boundary, separate transmission glazing, interior seats, instruments and pilots. Doors, handles, service seams, rivets, turbine cowls, exhausts, skids, antennas, stabilizers and rescue markings are separate assemblies. Main and tail blades use animated rotation with a half-frame shutter. The tail rotor uses ZYX rotation order to preserve its local spin axis.

An asymmetric foreground seed-head bank frames the aircraft. Shorter clustered turf, concrete aggregate and sparse exposed soil blend the pad contact. Overlapping landforms and branched woodland provide the distant vista. Closed haze bounds begin beyond the aircraft field.

Four full-resolution diagnostic frames were rendered at frames 1, 80, 160 and 240. Two targeted refinement iterations improved ground-turf density, lowered non-bank grasses, increased physical dust loft, corrected the volume shader's density multiplication, revealed the cockpit interior and improved background separation. Every iteration was inspected as full frames, a contact sheet and aircraft crops. The final dust optical multiplier is 8, reduced from the last diagnostic value of 15 to retain aircraft contrast.

## Physical integration

A seeded reduced-order airflow model combines an impinging rotor jet, outward ground flow, expanding vortex cores, azimuthal variation and crosswind. Its origin follows the same C2-continuous trajectory used by the aircraft. Newton-drag integration drives dust packets and 260 loose grass fragments. Damped springs drive 4864 rooted blades. Fine turf remains a static understorey.

The solver advances eight substeps per frame with dt = 0.00520833 s. Dust drag response is 0.14 s. Spring natural frequency is sqrt(42), approximately 6.48 rad/s. The estimated maximum-flow displacement is 0.46 voxel per substep. Gravity and settling terms are effective parameters, and sediment loading and airflow strengths were artist-calibrated.

Each frame deposits particle mass with one compact trilinear kernel into 0.26 m voxels. Grid mass conversion and optical extinction are separate. Maximum particle-to-grid relative mass error is 7.65 × 10^-7. Maximum total mass-accounting error is 4.20 × 10^-6 kg.

At frame 48 the 70th-percentile particle radius is 13.56 m. It reaches 19.81 m at frame 80 and 23.36 m at frame 120. At frame 80 the vertical 10th, median and 90th percentiles are 0.19, 0.84 and 1.73 m. Airborne mass falls from 10.96 kg at frame 80 to 4.62 kg at frame 240. Fresh entrainment has stopped by frame 200. Maximum loose-fragment horizontal travel is 27.63 m. Sampled VDB checksums differ across the sequence.

Grass motion is embedded as spring-derived shape-key snapshots every eight frames, with linear interpolation. Debris positions are sampled every four frames. A final contact audit masked nine dynamic and seven static blades within the 6.32 m pad exclusion, including six dynamic roots inside the concrete radius. The full sequence was rerendered after this correction.

Projected aircraft bounds remain fully framed through frame 160. The final skid corners leave the image between frames 225 and 230, giving approximately 0.4 s of aftermath.

## Cache policy and rebuilding

All VDB grids, integration arrays and temporary caches reside under `$ARGUS_TMP/case_helicopter_takeoff_r0`. The Blender file links that RAM-disk sequence. Dust playback therefore depends on those files. A RAM-disk reset requires regeneration.

Rebuild from this folder with the following command. Local OpenVDB and NumPy dependencies are retained in `.deps`.

```bash
$ARGUS_PYTHON make_scene.py --pipeline
```

The pipeline bakes all 240 physics frames, reconstructs the scene, performs four OPTIX render ranges, encodes H.264 yuv420p and runs the supplied inspection utility.

## Remaining gaps

The distant tree foliage and ridge silhouettes retain a procedural appearance. The dust reads as a broad ground-hugging sheet, with fine vortex structure and individual debris less legible than the bulk plume. The aircraft is a generic rescue design and some mechanical details are simplified. Scene-linear neutral-patch sun/shade calibration remains unverified. The exported volume sequence contains density, while rotor motion blur is evaluated from animated geometry.


## Final verification and timing

All 240 PNG files were decoded and checked individually at 1280 × 720. FFprobe reports H.264, yuv420p, 24/1 fps, 240 frames and an exact 10.000000 s duration. A second full video decode returned 240 valid frames. Consecutive-frame mean differences remain above 1.38 display values, including the aftermath.

The supplied inspection tool was run on all final frames. Display-space mean luminance is 131.6, contrast standard deviation is 48.0 and Laplacian sharpness is 217.8. Highlight clipping and crushed-shadow percentages both round to 0.00%. Motion measurements across the four temporal quarters are 7.582, 7.378, 8.601 and 8.557. The tool emitted zero warnings. The final contact sheet, full-resolution frames, 1-to-1 aircraft crop, dust crop and departure frame 225 were visually inspected.

The saved scene reopens with the density grid sequence, metric units, AgX Medium High Contrast, 64 samples, 32 transparent bounces, eight transmission bounces and two volume bounces. The contact modifier removes 45 dynamic blade vertices, matching nine excluded blades. Static exclusions were applied to the mesh. No VDB, UNI, BPHYS, NPZ or NPY cache files remain in the shared workspace.

The first final-bake and sequence-render launch occurred 19 min 15 s into the 58-minute budget, within the 35% limit. Four OPTIX workers rendered each sequence. The contact-corrected pass took approximately 6.5 minutes. Encoding, final inspection and delivery checks finished about 36 minutes after task start, leaving approximately 22 minutes before the hard deadline.


## Repair & Measured Delta

This section records the final F4 repair. Earlier sections document the supplied baseline.

### Evolved airflow and transport

The shared airflow now uses face-sampled MAC velocities, midpoint self-advection, a moving actuator disk and a PCG pressure projection. Terrain and pad faces enforce zero normal flow, with open outer pressure boundaries. The final airflow grid is 136 × 132 × 52 at 0.4 m spacing. Extending its upper boundary gives the departing disk envelope 5.36 m of clearance.

The disk target of 14 m/s, 2 m target roll scale and confinement coefficient k = 0.055 are artistic model parameters. Confinement strengthens existing ground-impact curl with a bounded 2.5% local velocity impulse. Adaptive gas timesteps use CFL 0.65. Sediment and grass advance with 16 substeps per frame, dt = 0.00260417 s.

The seeded finite soil reservoir totals 14.3358 kg and includes patchy exposed-soil availability. Grain drag times span 0.045–0.175 s, with effective settling accelerations of 0.25–1.05 m/s². Fragments use the same projected field, finite release, drag, vertical plate response, gravity and terrain/pad collisions. Their orientation follows velocity and sampled shear. Rooted grass uses damped springs driven by that field.

### Measured checks

- The 12-frame solver benchmark took 1.88 s. The final 240-frame airflow bake took 25.64 s and sediment integration plus VDB export took 127.65 s.
- Minimum RMS-divergence reduction was 500.6×. Maximum measured post-step CFL was 0.657.
- The inspected center-plane curl region spans eight vertical cells and 22 horizontal cells. Six consecutive velocity correlations at frames 90–96 range from 0.999800 to 0.999822. Density slices and velocity arrows are available as six hidden diagnostic meshes and PNGs in `out/flow_diagnostics/`.
- Maximum total sediment balance error was 1.76e-06 kg. Maximum particle-to-grid relative mass error was 6.6e-07. Accounting includes the remaining reservoir, airborne, deposited and escaped mass.
- 241 of 260 finite fragments were released. Their separate reservoir balances to 0.052 kg. Maximum horizontal travel was 22.02 m and maximum world height was 1.61 m.

### Volume, motion and cinema checks

All 240 VDB files contain `density` and `velocity` with matching transforms. Sampled checksums differ across the timeline. Blender uses velocity units of SECOND with scale 1.0. The shader links Volume Info Density through a multiplier to Principled Volume. The final extinction multiplier is 22.639, calibrated to optical depth 1.05 from measured roll columns. Volume blur was checked against a blur-disabled crop.

Grass has 121 physical snapshots plus its rest shape. Grass weights and fixed-topology fragment transforms use LINEAR interpolation every two frames, including the terminal frame. The shot carries through flight(t), continuous main/tail rotor rotation, the half-frame shutter, metre-scale geometry, the low dolly, AgX Medium High Contrast and 32 transparent bounces.

Three full-resolution look-development passes and two targeted refinement iterations were inspected. The final frames 1, 48, 96, 144, 192 and 240, contact sheet and 1-to-1 crops were checked. Final telemetry reports luminance 130.4, contrast 51.2 and sharpness 290.8, with zero inspection warnings and highlight/shadow clipping both rounding to 0.00%.

### Delivery and storage

The first complete-sequence launch occurred 19 min 17 s after task start. A later boundary correction regenerated the simulation and every frame. Four OPTIX processes used GPU device entries 0, 1, 0 and 3 after earlier GPU 2 contention. The final PNG save span was 7.17 min. Every PNG postdates the final scene save.

All 240 PNGs and all 240 encoded video frames were decoded at 1280 × 720. FFprobe confirms H.264, yuv420p, 24 fps and exactly 10 s. Minimum consecutive-frame mean difference is 2.945. The final scene reopens with both volume grids and the retained pad exclusion. Deliverables and this note finished about 47.0 min after start, leaving about 13.0 min within the 60-minute budget.

Every simulation array and VDB cache resides in `$ARGUS_TMP/case_helicopter_takeoff_r0_g1`. Scene volume playback depends on that RAM-disk sequence. A RAM-disk reset requires regeneration. Rebuild with the following command.

```bash
ARGUS_RENDER_GPUS=0,1,0,3 $ARGUS_PYTHON make_scene.py --pipeline
```

### Remaining limitations

The 0.4 m airflow grid smooths smaller eddies, and gas-to-grain coupling is one-way. Near-ground sampling uses a resolved roughness-layer approximation. Late dust retains broad curling ribbons, while individual fragments are subtle in wide framing. Static seed-stalk geometry limits foreground gust expression. Procedural ridges, tree crowns and some aircraft assemblies retain the baseline's simplified appearance.

## Repair & Measured Delta — Botanical crowns and field-edge screening

This section records the current TASK.md delivery. The preceding sections describe the inherited attempts.

### Construction and preservation

Five unequal broadleaf crown variants and three shrub variants replace the skeletal woodland. Each combines curved trunk, branch and terminal-spray structures with individually curved mesh leaves. Tree variants contain 25,740 leaves each, and shrub variants contain 22,880. Geometry Nodes select collection instances with seeded index, rotation and scale variation. The 47 existing tree roots are retained, with 24 added edge trees and 214 overlapping shrubs arranged in irregular islands. Roots follow terrain height and remain beyond the pad clearance.

Leaf shading mixes Principled and Translucent BSDFs at 0.36 with roughness 0.57. Both use the same leaf-local color field, with a darker central and lateral vein pattern in UV space. The protected-assembly audit compared geometry hashes and matrices for 1,478 objects and recorded zero changes. Terrain elevations, distant landforms, pad exclusion, grass response, aircraft, camera trajectory and lighting retain their approved configuration.

### Look development and measured delta

The inherited baseline and final woodland were evaluated with beauty, opaque silhouette and direct-sun-disabled renders at frames 1 and 240. Diagnostic material and light assignments were restored. Three full-resolution stages at frames 1, 72, 168 and 240 are retained in `out/preview/`, including two refinements. The teacher's hero, sheet and detail images, final full frames, and 1-to-1 background crops were visually inspected during continuation.

- Background pixels with a mean absolute RGB change above eight display levels occupy 10.208% of the opening delivery image and 22.916% of the final image. At a stricter threshold of twelve levels, the values are 9.827% and 16.824%. The measurement uses rows 0–499 and the full image area as denominator. It measures visible change and includes shading and sample-count differences.
- Independent unlit botanical silhouette masks occupy 9.737% and 13.903% of the full image. Crowns have overlapping sprays, internal shaded gaps, irregular contours and intermittent visible trunks.
- An occluded emissive perimeter probe measures longest exposed edge runs of 33 pixels at frame 1 and 35 pixels at frame 240, approximately 2.58% and 2.73% of image width. Both fall below the 6% target. The probe is an eight-sample diagnostic, so the values are approximate.
- The supplied inspection utility reports final mean luminance 123.9, contrast 54.4 and Laplacian sharpness 213.4. Highlight clipping and crushed shadows round to 0.00%, with zero warnings. Temporal-quarter motion values are 7.655, 10.224, 10.317 and 9.442.

### Resumed delivery and verification

The interrupted run had saved the final scene and completed 236 valid PNGs. Continuation rendered only frames 237–240 on GPU 2 with Cycles OPTIX, 64 samples and denoising, then used the existing `--encode` pipeline entry point. The original full-sequence launch used four OPTIX workers. Every delivery PNG postdates the final scene save. Including the interruption and recovery, the PNG save span was 9.01 minutes.

All 240 PNGs and all 240 encoded video frames decode at 1280 × 720. FFprobe confirms H.264, yuv420p, 24 fps and exactly 10 seconds. Minimum consecutive-frame mean RGB difference is 2.905. The final scene reopens with AgX Medium High Contrast, 64 samples, denoising, DOF, a half-frame motion-blur shutter, 32 transparent bounces, eight transmission bounces and two volume bounces. Verification finished 23.94 minutes after the recorded task start.

All 240 linked VDB files exist under `$ARGUS_TMP/case_helicopter_takeoff_r0_m1`. The workspace contains zero VDB, UNI, BPHYS, NPY or NPZ cache files. Scene dust playback depends on that RAM-disk sequence and requires regeneration after a RAM-disk reset. The complete rebuild remains available through the following command.

```bash
ARGUS_RENDER_GPUS=0,1,2,3 $ARGUS_PYTHON make_scene.py --pipeline
```

### Remaining limitations and execution deviation

The original broad, smooth terrain silhouettes, simplified aircraft construction, static seed stalks and late curling dust ribbons remain visible. Backlit differentiation is present but subtle under the approved lighting. The initial continuation instruction check probed ancestor `AGENTS.md` paths outside the isolated task folder. Those probes returned no matching files.
