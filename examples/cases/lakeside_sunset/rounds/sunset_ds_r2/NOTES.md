# Sunset over a lake on a windy evening -- NOTES

Pipeline: `make_scene.py` (build -> `out/scene.blend`; `render A B [spp] [outdir]` ->
`out/frames/####.png`; ffmpeg -> `out/video.mp4`). 1280x720, 24 fps, 240 frames, fixed camera.
Cycles GPU (CUDA, GPU1 with GPU0 shared by other jobs), AgX Medium High Contrast.
Assets read from `assets_scenes/sky` (Poly Haven island_tree_01, grass_medium_01, leafy_grass
texture); everything else procedural.

## Scene / composition
* Camera at (0,-16,2.0) m, 35 mm, pitched 1.9 deg up, fixed. Horizon ~44% up the frame,
  waterline ~22%, foreground grass bottom ~25%.
* Lake: Ocean modifier JONSWAP, wind 9 m/s, spatial size 70 m, 6x6 seamless repeats (420 m),
  resolution 8, choppiness 0.9, time keyframed 0->10 s linearly; a large flat sheet carries the
  lake to the horizon. Water: Principled, base (0.004,0.009,0.011), roughness 0.09, IOR 1.333,
  two animated 4D-noise bump layers for wind ripples.
* Bank: procedural mesh (shoreline sine curve, 0.075 slope + noise), ground material from the
  Poly Haven leafy_grass texture, darkened.
* Grass: procedural low-poly clumps (14-16 curved blades, 42-48 tris) scattered by geometry
  nodes, density 55/m^2 in the visible bank region (~25-30k instances), random scale/rotation.
* Tree: island_tree_01_LOD1, decimated to 16.8k tris (it is a silhouette framing the left third),
  deformed per frame by a Set Position geometry-node wind (travelling gust + high-frequency leaf
  flutter, amplitude weighted by height^1.7).
* Far shore: dark tree-line ribbon + low shoreline ridge + far atmospheric-haze hills.
* Clouds: one real volumetric slab (x +-16 km, y 2..30 km, z 0.4..2.6 km) with Principled Volume,
  density from a 4D noise (scale 2500 m, z squashed x2.2, detail 7, roughness 0.56) eroded by a
  420 m noise (weight 0.22), smoothstep coverage, flat base ~1.1 km, rounded top ~2.2 km, border
  fades; noise coordinates advected by 13 m/s wind and W evolving over the 10 s.

## Cards applied
### S1 horizon-sunset-sky-with-split-glint-and-cloud-underlighting
* Nishita sky, sun elevation 2.15 deg, dust 1.05, ozone 1.2, strength 0.165, mixed with
  `Is Camera Ray`: camera sees the sun disc, diffuse lighting uses a sun-free copy. A zenith
  gradient grade (warm horizon -> cool blue top) is applied to both copies.
* Three sun lamps: main (0.9 deg, (1,0.52,0.26), 3.05, visible_glossy=False), water glint
  (1.4 deg, (1,0.50,0.22), 6.5, glossy only), cloud-underside sun (elevation -2.6 deg, deep
  orange, 7.0, light-linked to the cloud collection).
* AgX Medium High Contrast, exposure -0.30.
* Check (measured on the final frame in `measure.py` output): sky mean RGB / water V>220
  fraction / blown pixels are listed at the bottom.

### S2 drifting-3d-stratocumulus-volume-layer
* One big volume slab as above, 4D noise advected by the wind, 4D W evolution, vertical profile
  with flat bases and rounded tops, border fades so no box edge is visible.
* Check: frames 1 / 120 / 240 compared; sky phase-correlation drift listed at the bottom.

### S3 wind-driven-ocean-ripples-swaying-shore-tree-and-gusty-meadow
* Ocean modifier + animated 4D-noise ripple bump (wind-driven lake).
* Grass instances lean with a travelling 4D gust field `pos - wind_dir*1.05*t` plus a harmonic
  sway with a per-instance phase; the same field drives the tree (bend + leaf flutter).
* Tree placed on the left third of the shore; far shoreline + haze hills on the horizon.
* Check: per-region frame-to-frame motion (sky / water / grass+tree) listed at the bottom.

## What I checked and what is still wrong
* Geometry: scene must stay light enough under the heavy shared CPU load (load average ~390 on
  180 cores). The Poly Haven tree (490k tris) and 30k heavy grass clumps made Cycles sync take
  30-90 s/frame; decimating the tree and generating 42-48-tri grass clumps brought it to a few
  seconds of sync and the frames finish.
* Motion: measured mean absolute frame-to-frame difference per region; see numbers.
* The big remaining visual weaknesses: the sky is still a fairly hazy peach rather than a
  deep blue/orange sunset (the Nishita sky is viewed only 0-16 deg above the horizon, so most of
  the frame is the dusty horizon layer); the near water is a bright orange mirror and the sun
  path is mostly a small bright patch rather than thousands of sparkles; the far-shore reflection
  makes a rough grey band just below the horizon; the tree lost most of its leaf cards in the
  decimation and reads as a wind-blown bare tree.

## Measurements
(to be filled from measure.py on the final frame set)
