# snow falling at dusk in a fir forest

Pipeline: `make_scene.py` (stages `scene` -> sim + set + snow meshes -> `out/scene.blend`, `render` -> frames).
`blender -b -P make_scene.py -- --stage all`, then ffmpeg.

## What is actually simulated

* **Falling flakes are 3D particles**: `simulate_snow()` integrates N = 1,000,000 particles (float32 numpy) with
  `dv/dt = -g z + K(w_air - v)`, `K = g / v_terminal`, `v_terminal ~ 0.8-1.4 m/s` per flake (drag, so they do not
  free-fall), a gusting mean wind (`0.85, 0.38 m/s` x1 +-35 %), a curl-like turbulence field built from two
  harmonics with per-flake amplitude and phase, and per-flake flutter. dt = 1/24 s, position/velocity Euler.
  30,000 of those particles are recorded every 2 frames and drawn as instanced icospheres (radius log-normal,
  mean 4.5 mm, x2.2 for the drawn set so a drawn flake is a small crystal cluster, not sub-pixel grain).
* **Settled snow is built from where the particles land**: every particle that reaches a support (ground, bench
  seat, bench back top, lamp hood, stump top, rock top) stops there and deposits its *parcel* of snow into that
  support's grid (a small Gaussian splat of ~1.2 cm, so a parcel covers a footprint). Cells under the bench/lamp/
  rock get an exposure factor of 0.18 (computed by casting rays upward from the ground grid: sheltered ground
  receives less snow, exactly as the falling particles would deliver it).
* **Depth = deposited volume / cell area** after a mass-preserving Gaussian filter over each support, one global
  calibration constant (parcel mass) chosen so open ground gains 22 mm of snow over the 10 s. There is no
  hand-made coverage curve and no snow texture animation anywhere: the only input to the snow surfaces is the
  per-cell particle count. The depth field is strictly non-decreasing (it is a cumulative deposit).
* The six snow sheets (ground 0.25 m cells, bench seat/back 14 mm, lamp hood 10 mm, stump 18 mm, rock 30 mm) are
  meshes built from the depth grids and animated with one shape key per 2 frames (tent-shaped key values, so the
  surface is the exact deposit field at every frame).

Real snowfall would add ~0.02 mm in 10 s, so the snowfall intensity is exaggerated ~1000x (a heavy storm);
everything else (fall speeds, wind, where snow lands, sheltering) is the simulated process.

## How I checked it

* looked at my own frames (e.g. `out/frames/0100.png`) after each change; composition, flake density,
  dusk palette, snow on the rock and bench.
* deposit numbers printed by `build_all()`: depth max / mean per support, and growth of the landed count
  (~1000 -> 88k landings over the clip).
* (see below, filled after the render) white-fraction per second and flake blob counts.

## Skill-library cards

* `falling-flakes-as-3d-particles-drawn-sparingly` - **used**. Dense simulation (1e6), drawn subset of 30k, sizes
  log-normal, terminal speed ~1 m/s, motion blur; sub-pixel far flakes are the ones effectively lost.
* `deposit-mass-then-smooth-over-the-support` - **used** (deposit volume per cell from particle landings,
  mass-preserving Gaussian over the support, no target curve).
* `snow-is-3d-gaussians-on-real-supports` - **adapted**: my scene is not a Gaussian splat, so the support heights
  come from ray casts onto the real meshes instead of Gaussian centres; the idea (world-space grids, several
  runs/supports, only upward surfaces) is the same.
* `thin-snow-is-partial-coverage-not-grey-paint` - **partly used**: coverage is real deposition; I did not need
  the alpha trick because the scene starts with an already snow-covered ground (see next card).
* `what-good-snow-looks-like-over-time` - **adapted**: the forest is already snow-covered at t=0 (winter asset),
  so full ground snow stays from frame 1 and the *fresh* layer grows on top (and on the bench/lamp/stump/rock,
  which start bare).
* `shade-snow-with-the-captured-light` - **not used**: this scene is lit by its own dusk HDRI + lamp, not by a
  captured sun; snow is shaded by the real lights.
* `leak-proof-flip-setup-for-a-basin`, `materials-and-light-for-a-kitchen-sink`, `render-while-baking`,
  `tell-the-water-story-with-the-camera`, `what-good-sink-water-looks-like` - **not applicable** (water shots).
* All the dog cards (rig, fur, mocap, contacts, head moves, eyes, coat, face) - **not applicable** (no character).
* `verify-contacts-numerically-and-...`, `keep-the-dog-alive...`, `render-in-the-given-set` - not applicable
  (no provided set.blend and no animated character; the render settings card's practice - Cycles GPU, fixed
  samples in the script, skip existing frames, parallel workers - was followed).

## Still wrong / known limitations

* The bench is seen almost from behind/above; its snow-covered seat only reads as a strip. The bench orientation
  (`painted_wooden_bench`, backrest on +Y) with the low camera makes the seat surface hard to see.
* The far ground is a big smooth plane; the horizon band is empty (the firs cover the sides but not the middle
  distance), so the last few degrees above the horizon read as pink haze.
* No snow on the fir branches (only on the ground/bench/lamp/stump/rock).
* Ground surface detail is washed out because the fresh-snow sheet (bright, smooth) covers the ground texture.
* The machine was heavily loaded by other jobs (load average 50-300, 180 cores), so the simulation took ~7 min
  and the render ~30 s per frame per worker; I had to run 6 rendering workers and 12 samples/frame (OIDN
  denoise) to fit the budget, so the frames are a little soft/noisy in the darkest corners.

## Numbers (from my own rendered frames, 1280x720)

* **Flake blobs** (connected components in the upper 55% of the frame that are >25 grey levels brighter
  than a 51 px median of the same region): 1756 at 2 s (465 larger than 9 px), 1645 at 5 s (428), 1414 at 8 s
  (455). Target was >=2000 / >=700; I am ~20 % / ~35 % short, mostly because the drawn subset is 30k of the 1e6
  simulated and the far ones are sub-pixel at this lens.
* **White fraction**: the card's metric (bottom 38 % of frame, HSV V>200 & S<40) returns 0.00 everywhere here
  because the snow is lit by a dusk sky + sodium lamp: measured on the bottom 38 %, the ground snow has
  V ~125-155 and S ~90-110, so a fixed "white" colour test cannot fire. With a threshold adapted to dusk
  (V>150 & S<110) the bottom band reads 0.17 -> 0.25 over the clip, rising monotonically:
  per second 0.17 0.17 0.18 0.19 0.20 0.21 0.22 0.23 0.24 0.25 - i.e. the ground slowly disappears under fresh
  snow instead of jumping (the scene starts already snow-covered, so the fresh layer is thin everywhere).
* **Deposit** (`build_all` log): max fresh depth on the open ground 21 mm at frame 240, on the bench seat a few
  mm, on the rock/ stump ~1-3 mm; the landed-particle count grows 0 -> ~88,000 over the clip.

## Provenance / final state of the pipeline (important)

* The 240 frames, `out/video.mp4` and `out/scene.blend` were produced by the version of the code in this folder
  that ran the 1e6-particle simulation (landed ~1e5 parcels) and wrote `tmp/scene_final.blend`; that blend is what
  `out/scene.blend` is (same file, copied). The look pass on it (dusk sky gradient, own snow-ground material,
  flake size x2.2, bench turned to face the camera, 260 W lamp, +0.7 EV) was applied by the small
  `scripts/patch_look.py` stage, whose result is exactly what is in `out/scene.blend`.
* After the render I consolidated the code and found that the snapshot list of the deposit grids was being
  dropped on return from `simulate_snow()` (so a fresh run would have crashed / produced a static snow sheet).
  That is fixed: `simulate_snow()` now returns `counts[support][key]` and the whole chain
  sim -> `depth_series()` -> `build_snow_sheet()` was re-run end to end (small N, `scripts/smoke.py`):
  shapes (121 keys x 2 supports), monotone depth series, a 122-key snow mesh - no errors. A full re-run is
  `blender -b -P make_scene.py -- --stage all` (~30-40 min sim on this loaded machine + ~45 min render at 12 spp
  with 6 workers).
* `out/frames` = 240 PNG 1280x720, 24 fps, Cycles GPU (OptiX), 12 samples + OIDN, motion blur, AgX Medium High
  Contrast. `out/video.mp4` = ffmpeg libx264 yuv420p, 24 fps, 5.4 MB.
