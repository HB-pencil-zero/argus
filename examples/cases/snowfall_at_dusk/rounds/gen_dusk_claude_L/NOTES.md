# Snow falling at dusk in a fir forest — notes

## What I made
- `make_scene.py`: the whole pipeline (Blender 4.5 + numpy). Stages: `build` (scene + support grids, then it calls
  `python make_scene.py sim` for the multiprocess particle simulation, saves `out/scene.blend`), `render A B STEP`
  (applies the cached simulation state for each frame, then renders), `video` (ffmpeg). `check.py` holds the checks.
- Scene: Poly Haven fir trees (333 trees: fir_tree_01 a/b/c and fir_sapling_medium a/b/c, LOD0 near, LOD1 far),
  street_lamp_01 (a warm 750 W point light in the bulb, emissive bulb, glass), painted_wooden_bench, tree_stump_01 and
  4 mossy rocks, on a gently undulating ground (brown_mud_leaves_01 texture). Lighting: winter_evening HDRI (cool and
  dim), a dark blue dusk gradient for camera rays, plus mist and fog glow in the compositor. Camera: 28 mm lens,
  pushes in slowly from 9.6 m to 5.8 m from the bench over 10 s (smoothstep blend), depth of field on the bench.
- Cycles on the GPU (OptiX), 32 spp + OIDN, 1280×720, 240 frames, `out/video.mp4` (libx264, yuv420p, 24 fps).

## Snow physics (no hand-made curves)
- Every flake is a 3D particle stepped at 1/48 s (24 fps × 2 substeps):
  dv/dt = g + k·(wind(x,t) − v), with k = g / v_terminal and v_terminal 0.75–1.3 m/s per flake, implicit drag.
  Wind = a base breeze (0.55, 0.22) m/s with gusts, plus space- and time-varying swirl modes and a vertical
  component, plus a per-flake flutter.
- Collisions (segment crossing per substep):
  * ground: the analytic terrain;
  * bench, lamp, stump and rocks: multi-layer support height fields made by ray casting each mesh straight down
    (2–3 cm cells, up to 5 layers per column, only upward-facing hits). So the bench seat, the backrest top rail,
    the lower shelf and the lamp top each catch snow, and the ground under the seat is sheltered;
  * fir canopies: porous capture. Each tree has a radial profile measured from its mesh; a particle inside the crown
    is captured with probability 1 − exp(−λ·density·Δz).
- Deposit: 12.5 M importance-sampled particles (denser sampling near the set; each particle carries weight 1/ρ). Every
  landing writes (frame, cell, volume). The settled depth at frame f is the sum of all landings up to f divided by
  the cell area, with mild smoothing (on objects: mass-preserving neighbour averaging over the shell; the rims are
  thinned so the snow cushions round off). The volume per particle is calibrated once so that open ground holds about
  3.4 cm at 10 s. The cover therefore comes only from where and when particles landed.
- Rendering the deposit: the ground mesh (3 cm cells near the set) is displaced by the depth, and its material mixes
  snow over the leaf litter by coverage = smoothstep(depth / 3.2 cm) against a fixed world-space grain. Thin snow
  shows as specks, not a grey film. Object snow is a shell mesh over the support cells, raised by the local depth.
  Snow caught by the canopies is placed as small flattened snow clumps on the nearest branch surface, at the time
  and place of each capture (about 120 k clumps by 10 s).
- Visible falling snow: a separate dense run with the same physics. It uses a 45 × 46 × 11 m box with continuous inflow
  at the top (about 48 k airborne flakes), and each frame is culled to the camera frustum (about 7.5 k drawn).
  Flake diameters are log-normal (median 5.5 mm, 2–14 mm). Each flake is stretched along its own velocity over a
  1/60 s shutter. Sub-pixel flakes grow to 0.6 px with lower opacity, and only flakes beyond 14 m are thinned out.

## How I checked it
- Contact sheets of frames 1/72/144/240 and crops viewed at each iteration (4 iterations). Fixes made after looking:
  1. The HDRI horizon (a town) showed through the forest: replaced it with a dusk gradient for camera rays only.
  2. The forest was too sparse: went from 78 to 333 trees.
  3. The scene was too dark, so I raised the exposure.
  4. Tree snow read as cotton balls: made the clumps smaller and flatter.
- `check.py` results (final frames):
  * Ground deposit volume per second is monotonic: 48, 97, 144, 190, 235, 277, 317, 356, 392, 418 m³ (whole terrain).
  * Shelter (mean ground depth): open / under the canopy (< 0.8 m from a trunk) / under the bench seat:
    3 s: 14.6 / 12.1 / 2.0 mm; 6 s: 29.9 / 22.1 / 2.3 mm; 10 s: 49.3 / 32.5 / 3.0 mm.
  * Weighted landings on objects (volume at 10 s): bench 0.027 m³, lamp 0.008, stump 0.014, rocks 0.006–0.034.
  * Flake blobs (upper 55 %, > 25 grey levels above the temporal median of frames f−6..f+6):
    2 s: 7457 blobs, 657 > 9 px; 5 s: 8145, 762; 8 s: 7355, 777.
  * Mean absolute frame-to-frame difference per second (grey, 427×240):
    10.8 11.8 12.5 12.8 12.4 11.6 10.5 9.8 9.7 9.7.
  * Bottom 38 % of the frame: "white fraction" (V > 200, S < 40) is 0.00 in every second. At dusk the snow is never
    that bright. Dusk-adjusted measure, per second 0..10 (mean V / mean S / share with V > 110 and S < 60):
    V 56 57 65 76 91 102 107 109 109 108 106; S 150 149 134 114 96 85 79 79 80 83 84.
    The ground goes from brown litter to snow over about 0–6 s.
  * ffprobe: h264, 1280×720, yuv420p, 24/1, 240 frames.

## Skill cards
- snow-is-3d-gaussians-on-real-supports: used in adapted form. There are no Gaussians here, but the same idea: world-space
  support grids from the scene's own geometry (ray-cast multi-layer height fields), several layers per column (ground,
  shelf, seat, top rail), upward-facing surfaces only (normal z > 0.5 for snow shells). Check: snow stays on the seat, the
  rock tops and the lamp; it moves correctly with the camera push-in (it is 3D geometry); nothing floats in the frames.
- deposit-mass-then-smooth-over-the-support: used. Deposit = simulated landings (fall × exposure emerges from the
  collisions), accumulated volume, depth = volume / area, mass-preserving smoothing on each shell (never across from
  the ground to the bench). Check: the total grows monotonically; there is clearly less snow under the canopy and
  almost none under the bench.
- thin-snow-is-partial-coverage-not-grey-paint: used. Coverage = smoothstep of the depth, a fixed world-space grain (no
  boiling). Check: at 2–3 s the frames show white specks with the leaf litter between them (crop of frame 66), and
  there is no flicker of settled snow.
- shade-snow-with-the-captured-light: not applicable (a path-traced 3D scene, so lighting is physical: warm lamp pool,
  blue-grey shade).
- falling-flakes-as-3d-particles-drawn-sparingly: used: terminal speed of about 1 m/s, log-normal sizes, sub-pixel
  energy kept, motion stretch along velocity, a dense simulation, and only the far flakes thinned. Check: 7457 / 8145 / 7355
  blobs (target ≥ 2000) and 657 / 762 / 777 larger than 9 px (target ≥ 700: 2 s is slightly under).
- what-good-snow-looks-like-over-time: used as the target. The white-fraction numbers do not transfer to dusk (0 throughout,
  see above). In the adapted measure the cover grows smoothly, with no one-second jump; the dusting stage is visible at 2–4 s.
- render-while-baking / render-in-the-given-set: the idea was used. Parallel render workers skip existing frames, write to a
  temp name then rename, and claim each frame with a lock file. 6 workers on one GPU. Check: all 240 frames done.
- keep-the-dog-alive-every-second: only its motion measure was borrowed (per-second frame differences, listed above).
- Dog cards (rig, fur, mocap jump, contacts, head motion, coat, eye, face, body-follows-head, face sheet) and sink cards
  (FLIP basin, kitchen materials, water story, sink water): not applicable to this task, not used.

## What is still wrong / limits
- The cover saturates by about 6 s on open ground (3.2 cm is "full"). The last 4 s change mostly by depth and
  camera move, not by visible coverage. The snow also reads somewhat warm-pink/grey because of the HDRI and lamp tint,
  and it is never pure white.
- Canopy capture uses a porous radial crown model, not the actual needle mesh. Branch snow is instanced clumps
  snapped to the nearest branch surface, not a continuous layer, and it is fairly subtle.
- Two particle runs with the same physics: an importance-sampled deposit run and a dense visible-flake run. The
  flakes you see falling are not the same particles that build the cover.
- The lamp glass and the narrow parts of the lamp get little or no snow (2 cm support cells). Steep faces never
  hold snow.
- 32 spp + denoiser: slight noise or blotches in dark tree areas. The server was heavily loaded late in the render
  (frames went from 35 s to 150 s each).
- `out/scene.blend` holds the scene at frame 240. Its text block `snow_frame_handler.py` re-applies the cached
  simulation state ($TMPDIR/cache) on frame change when scripts are allowed. Without the cache, the blend shows only
  the last state.
