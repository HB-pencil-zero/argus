# Snowfall at dusk

The shot uses Poly Haven fir trees and young firs, the old street lamp, painted wooden bench, rocks, stump, and snowy-forest HDRI from the supplied read-only asset directory. Warm lantern light contrasts with blue dusk illumination and a light participating-volume haze. The camera moves forward continuously for ten seconds, traveling 2.36 m on a fixed 42 mm lens.

## Physical snow

`make_scene.py` contains the entire scene, simulation, baking, Cycles rendering, and FFmpeg pipeline. It integrates 40,000 three-dimensional precipitation particles at 48 Hz with gravity (9.81 m/s²), aerodynamic drag, and spatially varying wind. Particles collide with a 5 cm raster of ray-tested asset surfaces and a separate terrain layer. Foliage alpha is checked when sampling collision surfaces.

A 240-second numerical preroll uses weighted precipitation parcels to establish the earlier snowpack. Every contact adds a defined snow volume at its impact location, distributed with a normalized, surface-aware kernel. The ground and object snow meshes derive from those deposited volumes; cells with no deposited snow do not receive a snow surface. During the filmed ten seconds, particles continue falling and depositing smaller aggregate volumes. There is no painted coverage animation, image overlay, or texture-driven accumulation.

The final simulation recorded 467,365 landings, including 18,763 during the shot. Deposited volume is 161.504 m³, with a relative numerical mass error of approximately 3.12e-7. Mean snow depth over the terrain domain is about 4.7 cm. Full counters and parameters are in `out/simulation_stats.json`.

All 240 particle-position frames and the simulated snowpack snapshots are embedded as native absolute shape keys in `out/scene.blend`. No script auto-execution or external particle cache is needed for playback. The blend references the supplied source textures by absolute path. Intermediate arrays and caches are stored under `$TMPDIR/snow_physics`.

## Reproduction

Run from this folder:

```sh
__ARGUS_BLENDER__ -b -t 12 -P make_scene.py -- --stage all
```

Individual stages are `build`, `preview`, `render`, `encode`, and `verify`. The `all` and `encode` stages also run final format validation. Rendering supports `--start` and `--end` and skips existing frame files. Remove or relocate existing output frames before rerendering a changed scene. The first eleven frames used Cycles CUDA, and the remaining frames used Cycles OptiX after a performance check; both use the same scene and sampling settings. The pipeline uses Cycles OptiX on the GPU selected by `CUDA_VISIBLE_DEVICES`, 64 samples with adaptive sampling and denoising, 1280 × 720, 24 fps. FFmpeg encodes H.264 using libx264 and yuv420p.

## Checks and limitations

Preview frames were inspected visually, leading to a denser forest, a clean dusk background, smoother snow-cap geometry, and a lower camera. Particle animation was checked against the raw integrated trajectories after reopening the blend; the maximum coordinate discrepancy at frames 1, 120, and 240 was 1.05 mm, caused by floating-point shape-key interpolation at particle respawns. No source textures were missing. The ground and object deposition arrays were also checked for monotonic mass growth; both received new mass during the shot. All 240 PNGs were decoded and confirmed to be 1280 × 720. FFprobe confirmed a 10.000000 s H.264/yuv420p video at 24 fps with exactly 240 frames. FFmpeg decoded the complete video without errors. Final frames 1, 48, 96, 144, 192, and 240 were inspected together in `out/contact_sheet.jpg`. Reports are in `out/verification.json`, `out/scene_audit.json`, and `out/deposition_audit.json`.

This is a coarse physical deposition model, not a full snow-mechanics solver. Weighted preroll parcels represent many flakes; their rate is intended to build prior snowfall efficiently. Collision surfaces are sampled upper surfaces rather than a complete volumetric representation, so fine branches, vertical impacts, and stacked overhangs are approximate. The model omits flake-to-flake collisions, compaction, melting, and avalanches. Snow-cap meshing omits some isolated samples and rounds the extracted surface. Snowpack animation interpolates actual simulation snapshots once per second; airborne positions are baked every frame. The change in settled depth over ten seconds is deliberately subtle. Very near flakes can become out-of-focus blobs, and small foliage detail may show some denoising variation.
