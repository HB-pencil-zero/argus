# Kitchen sink — production notes

The deliverable is an 18.5-second, 444-frame shot at 1280 × 720 and 24 fps. Water is a real Blender Mantaflow FLIP simulation. The tap opens at frame 13, closes at 230, and the view cuts overhead at 255 while an animated collision stopper lifts. The final frames show the basin draining.

All 444 frames are complete. The video, every PNG, native fluid cache, and key story frames were checked.

## Reproduction and files

Run `${ARGUS_PYTHON} make_scene.py --pipeline --resolution 160 --samples 128` in this folder. The single script builds all geometry and materials, bakes, starts two interleaved GPU render workers, measures cached liquid volumes, and encodes with ffmpeg/libx264/yuv420p. It skips existing numbered PNGs, so remove or move those first when intentionally changing the scene.

`out/scene.blend` contains the scene and native simulation setup. The provided HDR environment is packed into the blend. Simulation caches are under `$TMPDIR/cache_final`, as required; they must be retained to scrub the baked simulation. The PNGs and MP4 are standalone. The build uses only the provided HDR asset; all geometry was constructed here.

The live render workers read Mantaflow's actual `.bobj.gz` surface meshes and `ppSnd_*.uni` secondary-particle positions while baking is in progress. This bypasses Blender's not-yet-saved “baked” flags. It does not invent, interpolate, hand animate, or shape-key water. Foam/bubble glints are small instances at the solver's secondary-particle locations. The saved blend uses the native fluid cache and particle systems.

## Card: leak-proof-flip-setup-for-a-basin

- The hidden collision obstacle is a solid counter-sized block, boolean-cut by a rounded basin cavity and a cylindrical drain bore. The thin visible rim is not used as the obstacle.
- The liquid domain is a tight 0.552 × 0.452 × 0.466 m box. I tested resolution 80, then measured a 176-resolution run, and selected 160 for the final time budget. Mesh scale is 2, positive/negative smoothing 2/2, mesh particle radius 1.6, FLIP ratio 0.97.
- Inflow is a 12 mm radius, 6 mm high cylinder inside the spout, surface distance 0, initial velocity 1 m/s downward. The inlet is keyframed on/off.
- Both minimum and maximum timesteps are 8. Fractional obstacles were disabled after the first coarse test lost volume; the revised test retained water and rose steadily.
- The stopper is an animated collision effector with one subframe. A cylindrical outflow lies below the drain bore. The stopper lifts 176 mm, sufficiently far to expose the drain in the overhead shot. A dark pipe surface below the outflow closes the view through the bore.
- Real secondary particles supply small bubble/spray glints. Primary FLIP particles are not rendered as water.

Checks: the revised resolution-80 fill test rose from 4.19 L at frame 48 to 13.73 L at frame 229, then approximately plateaued at 14.01 L at frame 254. Separate full-basin drain tests checked the stopper and circulation force. The original 60 mm diameter bore retained too much water; the final 82 mm bore and 92 mm stopper reduced the coarse-test volume from 14.50 L before opening to 1.11 L at frame 444 (7.6% remaining). Numeric containment checks count liquid-surface vertices below z=0.708 m and outside a 50 mm radius around the final bore (39 mm in the earlier narrow-drain tests). Final measurements are recorded below.

## Card: materials-and-light-for-a-kitchen-sink

Water uses Principled transmission 1, IOR 1.333, roughness 0.015, smooth shading, and weak blue-tinted volume absorption. The basin is metallic 1, roughness 0.22, anisotropy 0.6, with fine directional noise bump and a tangent. The faucet is chrome, metallic 1, roughness 0.05. Charcoal quartz has thresholded fine noise speckles and roughness 0.35; the wall has individual beveled white subway tiles and grout.

Lighting uses the supplied blinds HDR, a warm 150 W rectangular window light measuring 1.2 × 0.8 m, and a weaker cool strip reflection. Rendering uses Cycles OptiX on the assigned visible GPU, 128 samples with adaptive sampling and denoising, transmission/transparent bounces 16, glossy bounces 8, and AgX Medium High Contrast.

Checks: I inspected actual rendered empty, filling, full/near-full and overhead drain previews. This caught and fixed a cabinet block intruding into the basin, an overly bright counter, and insufficient drain clearance. Clear refraction, bright chrome reflections, brushed steel and counter speckles are visible. Final production-frame review is recorded below.

## Card: render-while-baking

The pipeline starts a bake process and two GPU workers which render odd/even frames as their caches arrive. Workers skip completed frames, render to a hidden temporary filename and atomically rename to the numbered PNG. Cache data and temporary simulation files use `$TMPDIR`.

Checks: final frames 0001 and 0002 were already rendered while the solver was only at frame 3, and the workers continued to follow the bake. Resolution-80/32-sample previews and a resolution-176 timing test informed the final 160/128-sample choice. Final frame count and elapsed completion are recorded below.

## Card: tell-the-water-story-with-the-camera

A slowly moving low three-quarter camera shows the tap, continuous falling stream, splash and rising level. At frame 255, the shot cuts to a close overhead view centered on the basin and drain. The stopper lifts between 255 and 274; a localized physical circulation force helps establish the draining swirl and fades out by frame 370. Props stay at the edges of the shot.

Checks: the low-view previews show the stream and impact together. The revised overhead preview clearly exposes the open drain below the raised stopper. Final contact sheet and beat checks are recorded below.

## Card: what-good-sink-water-looks-like

All liquid motion comes from FLIP, including splashes, surface agitation, drainage and remaining water. The vortex is a force acting on simulated liquid, not a drawn texture or an animated depression. Rendered whitewater also comes from Mantaflow's secondary-particle cache. There are no animated water planes, water shape keys or animated water textures.

Checks: the stream is continuous, the impact produces a lively splash, the pool has visible reflective/refractive structure, and the revised drain test falls in volume. I reduced an initially excessive circulation force after the preview showed unrealistically rising volume during drainage. Final per-second liquid volumes, full-basin and mid-drain checks follow below.

## Final verification

- All 444 PNG files, numbered 0001–0444, passed image integrity checks and are exactly 1280 × 720.
- ffprobe reports H.264, yuv420p, 24/1 fps, 444 decoded frames and 18.500000 seconds. ffmpeg decoded the entire MP4 without errors. See `out/verification.json`.
- Inspected the actual production frames at 1, 24, 48, 96, 144, 192, 240, 255, 280, 300, 336, 384 and the final contact sheet. The contact sheet is `out/contact_sheet.jpg`.
- Full-basin frame 240: clear rippling water and the submerged stopper are visible after the tap closes. Mid-drain frames 300–336: the open drain, falling level, inward-curving ripples and residual droplets are visible.
- The native Blender file was reopened to verify baked data, liquid mesh, secondary particles, the 160-resolution domain, fixed 8 substeps, inlet animation and the packed HDR. Native mesh counts are logged in `out/native_scene_verification.json`. The initially empty native domain is hidden during frames 1–12 so Blender cannot display its bounding box before liquid appears.
- All sampled frames have zero mesh vertices below the basin outside the drain-bore allowance. This is a sampled mesh-containment check, not a proof of perfect FLIP mass conservation.
- Final bake took 5760.35 seconds (96.0 minutes); rendering ran concurrently and finished with the bake. The 444-frame encode finished around 21:21 UTC, within about 140 minutes of starting work. Final checks and notes also fit the approximately 150-minute budget.

### Measured liquid mesh volume

Volumes come from signed tetrahedral sums over Mantaflow's triangle mesh, converted to litres. The metric includes the falling stream and detached liquid droplets, and does not count secondary whitewater as extra water. Times below use frame / 24; the video begins at frame 1, so presentation timestamps are one frame earlier.

| Time (s) | Frame | Liquid (L) |
|---:|---:|---:|

| 0.042 | 1 | 0.000 |
| 1.000 | 24 | 0.538 |
| 2.000 | 48 | 2.843 |
| 3.000 | 72 | 4.203 |
| 4.000 | 96 | 5.380 |
| 5.000 | 120 | 6.406 |
| 6.000 | 144 | 7.362 |
| 7.000 | 168 | 8.258 |
| 8.000 | 192 | 9.104 |
| 9.000 | 216 | 9.939 |
| 9.542 | 229 | 10.388 |
| 10.000 | 240 | 10.515 |
| 10.583 | 254 | 10.540 |
| 11.000 | 264 | 9.570 |
| 11.417 | 274 | 7.887 |
| 12.000 | 288 | 5.431 |
| 13.000 | 312 | 2.916 |
| 14.000 | 336 | 1.947 |
| 15.000 | 360 | 1.714 |
| 16.000 | 384 | 1.496 |
| 17.000 | 408 | 1.260 |
| 18.000 | 432 | 1.070 |
| 18.500 | 444 | 1.002 |

The volume rises throughout filling, plateaus from 10.515 L at frame 240 to 10.540 L at frame 254, and then falls to 1.002 L at frame 444. The ending retains 9.51% of peak volume as a shallow layer.

## Remaining limitations

- The basin finishes nearly empty, not perfectly dry: approximately one litre remains as a thin sheet and corner water. The flat floor and finite simulation resolution make the last drainage slow.
- The production fill reaches about half the basin depth rather than the card's target of roughly two thirds. The rise is clear and measured, but less deep than the coarse preview predicted.
- The inward rotation and depressed surface are subtle rather than a deep cinematic funnel. The raised pop-up stopper is unusually tall to expose the bore clearly; its lift briefly pulls a noticeable sheet of water upward.
- Stainless steel and water have strong HDR reflections, including a warm brown reflection from the supplied environment. The surface is clear, but the bright overhead reflection can obscure parts of the bottom.
- The faucet arch approaches the top edge late in the first camera move. The stream and impact remain in frame.
- The final resolution is 160 rather than the suggested approximately 176; this was chosen after timing the 176 trial to finish all 444 frames.
- Blender emits a dependency-graph warning about the animated vortex field's rigid-body relation. The bake completes, native caches load, and the fluid motion/volume checks pass.
- The cache is intentionally external under `$TMPDIR/cache_final`. Keep that directory with the blend for simulation playback; the PNG sequence and MP4 do not require it.
