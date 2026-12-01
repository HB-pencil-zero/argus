# Snow falling at dusk in a fir forest — notes

## Files
- `make_scene.py` – the whole pipeline (scene build, both snow simulations, flake cache, materials, render
  settings, saves `out/scene.blend`). `blender -b --factory-startup -P make_scene.py -- full`
- `render.py` – renders `out/frames/####.png` from `out/scene.blend` (Cycles, OptiX, GPU); run as 2 processes.
- `out/scene.blend`, `out/flakes.pc2` (point cache of the falling flakes, used by the blend),
  `out/cache/` (simulation results), `out/frames/0001..0240.png`, `out/video.mp4` (libx264, yuv420p, 24 fps).
- `sheet.py`, `render_test.py`, `inspect_assets.py`, `attrs.py`, `hdri_prev.py`, `depmap.py`, `check.py` – helpers
  used for checking (contact sheets, test renders, asset inspection, deposition map, frame statistics).
- Logs: `log_full.txt` (simulation run), `log_render_*.txt`.

## What I built
Scene: Poly Haven street lamp (glass split off so the point light inside shines through it, emissive bulb),
painted bench, tree stump, three moss rocks, ~350 `fir_tree_01` trees (LOD1 near, LOD2 far) scattered with
Poisson spacing around a clearing, 19 `fir_sapling_medium` young firs in the mid ground. The soil is a procedural
terrain under the snow. Light is the `snowy_park_01` HDRI dimmed and tinted blue (dusk) plus the warm lamp. Mist
pass + fog-glow in the compositor. The camera pushes in from 8.4 m to 4.7 m over 10 s (28 mm lens, f/5.6 DOF on
the bench, motion blur, 0.5 shutter).

Snow, all from particle simulation (no painted masks, no textures animating, no overlays):

1. **Deposition run (the snow already lying there).** 6 M flakes over the 14 x 17 m set area + 2.5 M over the
   whole 120 x 110 m forest. Each flake falls from 27 m (above the crowns) along its fall line: its own
   terminal speed (0.8–1.4 m/s) and a wind velocity drawn from the same mean wind + turbulence statistics used
   in the shot. It is ray-traced through a BVH of the real geometry (5.8 M polygons: bench, lamp, stump, rocks,
   114 nearest trees). Twig cards are alpha-tested with the twig alpha texture at the hit UV (flakes pass the
   holes between needles); faces steeper than ~73° shed the flake, which then falls straight down from there.
   Where a flake comes to rest it adds its volume:
   - on the ground → a 3 cm (set) / 25 cm (forest) deposit grid, slightly blurred, then relaxed to the angle of
     repose; displaced into the ground mesh (`snow_depth` attribute also drives soil showing through thin snow).
     So drifts, the wind shadow behind the bench/lamp/rocks and the bare tree wells under the crowns all come
     from where flakes actually land.
   - on bench / lamp / stump / rocks → a top-surface grid per object (8–15 mm cells), deposit counted per cell,
     blurred, limited at edges (no overhang), meshed and given a little thickness (snow caps).
   - on the fir trees → the deposited volume per polygon becomes a per-vertex `snow` attribute on the tree
     meshes, which mixes white into the twig material (only on upward faces).
2. **The shot (falling flakes).** ~600 k flakes in a 34 x 33 x 18 m box explicitly integrated
   (4 substeps/frame + 1 s pre-roll): gravity, drag towards the local wind (time constant = v_t / g), a
   divergence-free turbulent wind field (14 random Fourier modes advected by the mean wind 0.55/0.18 m/s) and
   a per-flake tumbling flutter. Collisions: snow surface (heightfield of the ground snow), and ray casts per
   frame segment against bench/lamp/rocks/stump/trees *and the snow caps* (twig cards alpha-tested). Landed flakes
   stay where they hit (they are visible lying on the snow). Flakes never in view are culled; the rest are
   written to `out/flakes.pc2` and drive a vertex mesh (Mesh Cache modifier) on which Geometry Nodes instances a
   flattened, randomly rotated ico flake (8–18 mm), so Cycles gets real deformation motion blur.

## How I checked
- Printed simulation statistics (flakes per outcome, ground depth mean/percentiles, cap depths, tree hits).
- Rendered test frames (first/last) at low samples and looked at them as small contact sheets / crops:
  found the fir cards had their UVs in a non-standard `UVMap` attribute (alpha test treated cards as opaque →
  trees caught 84 % of the snow) and fixed it; found the bench facing backwards; flakes too small → enlarged.
- Final run statistics (log_full.txt): deposition 6 M set flakes → 22 % reached the ground, 78 % caught in
  crowns/objects, 0.1 % lost; mean ground depth in the set area 4.4 cm (p5 1 cm, p95 10 cm); caps up to 13 cm on
  the bench, 12 cm on the big rock. Shot: 599 k flakes simulated, 209 k ever in view kept.
- `depmap.jpg`: top view of where deposition flakes landed – clearing gets most, tree wells under crowns are
  bare, the downwind side of bench/lamp/rocks is in a wind shadow. That is the structure of the ground snow.
- Final frames: contact sheets of frames 1/80/160/240 (`final.jpg`), full-res crops of frames 82 and 240
  (`crop2.jpg`, `crop3.jpg`): lamp-lit flakes with motion blur, bench seat/rail and rocks capped, no flicker.
  `check.py`: 240 frames, mean luminance 29–33 (no exposure jumps), frame-to-frame difference 3.9–4.3
  (steady, no pops); `ffprobe`: h264, yuv420p, 1280x720, 24 fps, 240 frames.
- Render: Cycles OptiX, 64 spp adaptive + OIDN, 3 processes sharing GPU 1, ~35 s/frame each, ~43 min total.

## Still wrong / limitations
- Deposition is a "steady snowfall" model: each flake follows a straight fall line with its own (statistically
  sampled) wind, not the full turbulent integration used for the shot flakes (that would be ~100x slower for
  8.5 M flakes). Ground snow depth is then smoothed and relaxed, so it is a bit softer than real drifts.
- Canopy interception (78 %) is high: the LOD1 twig cards are coarser than the real needles, so the forest
  floor between trees gets less snow than it probably should, and the soil texture shows through in places.
- Snow on the branches is a per-vertex attribute that whitens the twig material (from real hit counts), not
  geometry; it is subtle at this distance. Far background trees (>24 m) get no branch snow and no collisions.
- Flakes that land during the shot stay as tiny resting particles; they do not merge into the snow surface
  or change its height (10 s of snow is < 1 mm, so the surface is static during the shot).
- Flakes are small flattened ico spheres with a diffuse/translucent material, not crystal shapes; the very
  nearest flakes are not bokeh-blurred much (f/5.6), so foreground flakes look like sharp dots.
- The fog/mist is a compositor mist pass, not volumetric, so there are no light shafts around the lamp.
- The lamp's point light is a stand-in inside the glass (glass and bulb don't cast shadows).
