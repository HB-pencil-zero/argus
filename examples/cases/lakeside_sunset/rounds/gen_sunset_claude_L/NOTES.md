# Sunset over a lake on a windy evening — NOTES

## What is in this folder
- `make_scene.py` – the whole pipeline: `blender -b -P make_scene.py -- build` (builds and saves `out/scene.blend`),
  `blender -b out/scene.blend -P make_scene.py -- render START END STEP [SPP] [SCALE%] [OUTDIR]` (render worker,
  skips frames already on disk, writes to a temp name and then renames), `python make_scene.py video` (ffmpeg).
- `run_final.sh` – starts 3 render workers on GPU 0 (frames 1,4,7… / 2,5,8… / 3,6,9…), 32 spp + OptiX denoiser.
- `check_wind.py` – numeric checks on the scene (grass bend vs. wind, water wave height), output in `logs/check_wind.txt`.
- `check_frames.py` – checks on the rendered frames (motion per second per region, cloud drift, contact sheet).
- `out/scene.blend`, `out/frames/0001-0240.png` (1280x720), `out/video.mp4` (24 fps, 10 s, libx264, yuv420p).

## The scene
- Fixed camera 1.75 m above the lake, standing on a grassy bank, 35 mm lens, looking west at the sun.
  The sun is 3.2° up, 7° left of centre, just above a forested far shore 0.9–1.1 km away. The shore has
  a headland on the left and higher hills 3–7 km behind.
- **Sky**: Nishita physical sky (dust 2, air 1.6). The sun disc is shown to camera rays only. A Sun lamp at the same
  direction (0.545°, warm orange) does the lighting, so the glitter path on the waves lines up with the visible sun.
- **Clouds (real 3-D volume)**: a 32 km x 18.6 km x 0.9 km box (1.0–1.9 km altitude) with a Principled Volume.
  Density is 3-D noise (large-scale coverage plus 300–420 m detail). It has a flat-ish base, puffy tops (the
  threshold rises with height) and anisotropic scattering (g 0.55). Clouds self-shadow and are path-traced
  (Cycles, 1 volume bounce).
  A flat scene cannot light cloud bases from below the way the real curved Earth does at sunset. So a second,
  light-linked sun at −1.5° lights only the cloud collection (shadowed only by the clouds) and gives the warm
  pink-orange bases.
  **Drift**: the density field is defined in the space of an empty that moves with the wind aloft
  (40 m/s along the wind direction, keyframed linearly). The clouds are carried downwind as a volume, not a
  scrolled image.
- **Wind**: one direction for everything, 12° from +X (blowing left→right and slightly away from the camera).
- **Water (motion from the wind)**: a fan-shaped mesh in camera space (760 x ~1000 vertices, spacing grows 0.7 % per
  row with distance) with an **Ocean modifier**: JONSWAP spectrum, wind speed 9 m/s, fetch 4 km, wave direction =
  wind direction, alignment 0.6, depth 30 m, choppiness 0.5, time = frame/24.
  Waves are real displaced geometry. Beyond ~45–165 m the mesh is too coarse to carry the waves, so a GN modifier fades the
  geometric displacement there (using a stored rest position). Water roughness grows with distance
  (0.012 → 0.10) to stand in for the waves that are too small to see. Water material: dark, IOR 1.333,
  reflection only.
- **Grass (motion from the wind)**: Poly Haven `grass_medium_01` (tall/mid tufts) and `grass_medium_02` tufts, scattered
  by Geometry Nodes on the bank (Poisson, ~2.4 M vertices, scale 1.4–2.7). Each tuft remembers its root, then
  instances are realized and every vertex bends downwind:
  offset = W · s · 0.55 · h² / 0.6 m. The vertex is lowered by d²/2h so the blade keeps its length.
  The strength s = 0.25 + 0.85·gust + 0.7·flutter. Here gust = 4-D noise at (root − U·t)/4.5 m, a gust field
  **advected with the wind** at 5.5 m/s (frozen turbulence, so gust fronts sweep across the bank). Flutter is a
  faster per-tuft noise, and there is a small cross-wind sway. Ground: Poly Haven `brown_mud_leaves_01`, darkened.
- Far shore: a height-field with ~29 k low-poly conifer instances (GN) for a treeline silhouette.
- Render: Cycles OptiX, 32 spp adaptive + OptiX denoiser, AgX Medium High Contrast, exposure −2.1, fog-glow glare
  around the sun. About 12 s per frame with 3 workers sharing GPU 0.

## How I checked it
1. Test renders after every change (half/full res, contact sheets scp'd as small jpgs). Fixes made this way:
   - Overexposure: exposure 0 → −2.1, dust 3.5 → 2.
   - Crumpled-foil waves: the first Ocean setup gave Hs ≈ 0.43 m on a 24 m tile. I measured the displacement
     statistics for 4 spectra and rendered 4 variants side by side, then chose wave_scale 0.15, 60 m tile,
     alignment 0.6.
   - Water looked like sand: `blur_glossy` was on, so I turned it off.
   - Grass too sparse/short: density and scale increased.
   - Clouds dull grey: the under-light test showed the bases need the light-linked low sun.
2. **Clouds did not move in the first full render.** I checked numerically: brute-force/phase correlation of the
   sky band between frames 1 and 130 gave 0.0 px shift. The cause: the cloud advection was a driver on a shader Value
   node. Drivers evaluate (frame/24 was correct in the depsgraph), but with persistent data Cycles does not
   re-sync the shader. I replaced it with the moving-empty texture space, verified a shift of +15 px (640 wide) between
   frames 1 and 240 in a test, and re-rendered all frames.
3. `check_wind.py` (depsgraph, every 6th frame; rest pose = the same GN tree with the Set Position node muted):
   grass: 2.40 M vertices, top 10 % (tips) measured. Tip offset along the wind: mean 0.081 m over the clip, ranging
   0.064–0.094 m per sampled frame (gusts), std across tips 0.06–0.08 m (gust patches). Mean |across-wind| is only
   0.002–0.004 m, so the grass leans downwind everywhere, all the time, and pulses.
   Water: displacement z std at 8–30 m from the camera is 0.019–0.023 m (that band is already partly faded, so
   Hs ≈ 0.08 m there; the near water before the fade is about 2x that). Water heights change every frame (driven by
   the Ocean time).
4. `check_frames.py` on the final frames (grey, 320x180, mean |frame-to-frame difference| per second per region;
   sky = rows 0-50, water = rows 72-105, grass = rows 125-180):
   | second | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
   |---|---|---|---|---|---|---|---|---|---|---|
   | sky | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 | 0.10 |
   | water | 6.86 | 6.84 | 6.74 | 6.82 | 6.68 | 6.79 | 6.65 | 6.70 | 6.64 | 6.66 |
   | grass | 7.90 | 7.80 | 7.76 | 7.61 | 7.51 | 7.61 | 7.51 | 7.54 | 7.54 | 7.42 |

   Water and grass move strongly and evenly in every second; the sky changes slowly and smoothly (clouds drift).
   Cloud drift (brute-force shift of the high-passed sky band): +1 px per second at 320 px width in seconds 1, 5
   and 9, and +8 px from frame 1 to 217 (9 s), i.e. **~32 px rightwards (downwind) at 1280 px over 9 s**. Same
   direction as the grass lean and the wave travel. Video: `ffprobe` gives h264, yuv420p, 1280x720, 24 fps,
   240 frames.
5. Looked at the 12-frame contact sheet and at single full-res frames: the sun sits just above the treeline, the
   glitter path is under the sun, the waves are visibly wind-driven chop moving downwind, the grass leans downwind and pulses
   with gusts, and the clouds move slowly to the right.

## Skill cards (learned on other tasks)
| card | used? | how / check result |
|---|---|---|
| rig-a-scanned-mesh-without-tearing | no | no rigged character in this task |
| fur-as-hair-curves-carried-by-the-deformed-mesh | no | no fur. The same idea of storing the rest/root position and then deforming per frame is used for the grass roots (`root` attribute) and the water (`rest` attribute) |
| jump-from-real-dog-mocap | no | no character |
| verify-contacts-numerically-and-repair-per-frame | adapted (principle) | "verify numerically, don't trust eyeballing": grass bend and wave height measured from the evaluated depsgraph (`check_wind.py`); cloud drift measured by correlation on frames, which is what found the static-cloud bug |
| render-in-the-given-set | partly | items 2–3: parallel workers (3 on one GPU), PNGs that skip existing frames, samples/denoise/resolution set inside the render script (`setup_render`). Check: 240 frames at 1280x720 |
| keep-the-dog-alive-every-second | adapted (check only) | its metric (mean abs frame difference per second) is applied per region (sky / water / grass) to show every second has wind motion; values above |
| head-moves-like-a-dog, warm-cream-coat…, use-the-library-dog-eye, face-structure…, body-follows-the-head…, check-the-face… | no | dog-specific |
| snow-is-3d-gaussians…, deposit-mass…, thin-snow…, shade-snow…, falling-flakes…, what-good-snow… | no | no snow / Gaussian splats in this task |
| leak-proof-flip-setup-for-a-basin | no | no FLIP. The lake waves come from a wind-wave spectrum (Ocean modifier); a FLIP sim of a km-wide lake is not feasible |
| materials-and-light-for-a-kitchen-sink | partly | water as IOR 1.333 dielectric, AgX Medium High Contrast look, light clamp |
| render-while-baking | partly | item 2 (temp name + rename, skip existing → safe restarts). No bake needed: the Ocean modifier is evaluated per frame |
| tell-the-water-story-with-the-camera, what-good-sink-water-looks-like | no | the task demands a fixed camera; sink-specific |

## What is still wrong / limitations
- Cloud drift is slow on screen (~4 px/s at 1280 width, ~32 px measured over 9 s). Physically right for clouds 10–20 km
  away at 40 m/s, but a viewer might call the sky nearly static. The clouds translate rigidly (no shape
  evolution: the time-varying 4-D noise had to go when I removed the driver).
- The cloud layer looks soft/hazy and a bit flat. No aerial perspective toward the horizon. The underside colour comes from a
  light-linked fill sun (a cheat for Earth curvature).
- Near water on the left has broad smooth swells that read slightly like sand; there is no foam or whitecaps (correct for a
  lake at 9 m/s, but "windy" is mostly carried by the chop and the grass).
- Waves beyond ~150 m are only roughness (no geometry), so far water is a smooth sheen apart from the glitter path.
- Grass is mostly a dark silhouette (backlit); the near tufts are slightly soft from the denoiser. The far treeline is
  low-poly cones (fine at that distance, static: no wind sway on the far trees).
- 32 spp + denoiser: some faint temporal shimmer in the water glitter and grass edges.
