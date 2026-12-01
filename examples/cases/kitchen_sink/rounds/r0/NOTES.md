# Kitchen sink — simulation and delivery notes

## Scene and pipeline

`make_scene.py` builds the scene procedurally in Blender 4.5.10, bakes real Mantaflow FLIP liquid, renders PNG frames with Cycles, encodes H.264 with ffmpeg, and validates the outputs. The only supplied asset used is `blinds_4k.hdr`, packed into the blend file. Geometry, materials, lighting, camera, faucet, sink, stopper, chain, cabinetry, tiles, soap bottle, and folded cloth are constructed in the script.

The sequence is 480 frames at 24 fps (20 seconds), 1280 × 720. The tap opens at frame 8, runs through frame 204, and closes at frame 205. The stopper starts lifting at frame 239 and moves onto the counter by frame 281. The remaining time shows the basin draining through the open drain.

The water is a 128-cell Mantaflow liquid domain, with FLIP particles, a 2× reconstructed surface mesh, adaptive simulation timesteps, solid sink/stopper collision geometry, a downward liquid inflow at the faucet, and a liquid outflow below the physical drain. The stopper seals the opening before it lifts. Water uses a transmissive material with IOR 1.333 and subtle absorption. No hand-animated water mesh, shape key, or animated water texture is used. The faucet lever, stopper, and chain are animated solid objects.

The interrupted session left an incomplete non-resumable bake. It was retained in TMPDIR for comparison, and a complete fresh bake was started using the same physical setup. Early surface meshes were checked against the recovered meshes and matched byte for byte after decompression. The duration was extended from 16 to 20 seconds to allow more drainage.

## Reproduction

Run from this folder:

```sh
${ARGUS_PYTHON} make_scene.py
```

Individual stages are available with `--stage build`, `bake`, `polish`, `inspect`, `preview`, `render`, `encode`, or `verify`. `render` skips existing output frames and waits for the next completed fluid cache frame. To intentionally regenerate existing rendered frames after changing the scene, move or remove those PNGs first. The encode stage refuses an incomplete sequence.

The liquid cache is external, under `$TMPDIR/sink_liquid_cache_complete` (the absolute location is recorded in `out/validation.json`). Preserve this cache alongside `out/scene.blend` to inspect or re-render the simulation. Blender cannot pack Mantaflow caches into the blend file. Re-running the entire pipeline regenerates it. Temporary files and simulation caches are on the provided storage volume.

## Checks and limitations

The completed simulation was inspected from Blender's evaluated liquid meshes at 15 milestones. Liquid volume rises from 0.0263 scene cubic units at frame 20 to 0.5196 at frame 238, then falls to 0.04346 at frame 480: a 91.64% reduction. The sampled surface height rises from approximately 0.595 to 0.882 and returns to approximately 0.614 (basin floor: 0.58). These values are mesh-derived diagnostics, not calibrated real-world water measurements. Results are in `out/simulation_check.json`.

Visual review covered the empty basin, initial flow, rising water, faucet shutoff, plug lift, open drain, and late drainage. The background wall edge exposed by rebuilding was corrected before the final frame sequence was rendered. Final frame and video verification is recorded in `out/validation.json`.

Known limitations: a thin residual sheet/puddle remains on the nearly flat basin floor at the end; it does not become perfectly dry. The simulation uses a finite 128-cell grid, so small ripples and the water contact edge can appear slightly coarse. The tap flow and basin are scaled for a short demonstration rather than calibrated household flow rates. The stopper and chain move without a visible hand; the chain uses keyed rigid links rather than a chain physics simulation. The video has no audio.


## Delivery verification

Completed: 480 consecutive PNGs (`0001.png`–`0480.png`), each verified as a valid 1280 × 720 image. The MP4 is H.264 encoded with libx264, yuv420p, 24/1 fps, exactly 480 frames and 20.000 seconds. A complete ffmpeg decode passed without errors. All 480 fluid mesh cache files and all 480 fluid data cache files are present. The saved blend reports both data and mesh bakes complete, with the cache range ending at frame 480. `out/contact_sheet.jpg` shows eight milestones from the final rendered sequence; it was inspected along with full-resolution frames.

Cache used by this delivery: `<workspace path>`. Older interrupted renders, previews, backups, and debug output were moved into this task's TMPDIR so that `out/` contains the final deliverables and their check logs.
