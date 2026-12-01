# Sunset over a wide lake on a windy evening — notes

## What is in the scene (`make_scene.py`, one pipeline, builds everything from scratch)

Coordinates: camera at the origin on the south bank, +Y out across the lake, water plane at z = 0.

* **Camera** — fixed, 30 mm (58.7° H), 1280×720, 24 fps, 240 frames, pitched 3.2° up so the
  frame is ~60 % sky, ~18 % water, ~22 % foreground bank.
* **Sky** — custom world shader: elevation-based gradient (deep blue-violet zenith → magenta
  mid → hot orange horizon, exponent on the sine of elevation) plus a three-lobe sun glow
  (small hot core = disk, halo, broad warm glow) placed at the sun direction
  (elevation 2.4°, azimuth +11°). View transform Standard, exposure −0.35.
* **Sun** — sun lamp (energy 6, warm 1/.62/.34, 0.6° angular size) aligned with the sky disk,
  so water glitter, grass rim light and the cloud lighting are all consistent.
* **Clouds** — **real 3D volumes**: 30 ellipsoidal volume domains (icospheres scaled to
  150 m – 1.5 km wide, 60–400 m thick) placed procedurally in a cone around the sun at
  1.1–8 km distance and 300–1800 m altitude. Each has its own *Principled Volume* material
  with density = f(3D fBm noise, radial falloff, height shaping), i.e. the visible cloud shape
  is carved out of the volume by noise, not by geometry. They drift with the wind
  (key-framed object locations, ~15–30 m/s at cloud level) and their internal noise mapping is
  key-framed too, so the shapes slowly evolve. No textures/sequences are used for the clouds.
* **Lake** — a fan-shaped (perspective-density) grid, 260×320 verts from 13 m to 2.6 km,
  deformed by a Geometry-Nodes modifier: a sum of 6 dispersive sine waves
  (λ = 46 … 3.9 m, ω = √(gk)) travelling along the wind direction plus a 4-D-noise chop that is
  advected with the wind (noise W = time). Amplitude is faded with distance. Every frame the
  surface geometry really moves — the shading (Principled, IOR 1.333, roughness 0.035) picks up
  the sun glitter column from the moving normals; the fine ripple detail is a procedural
  (non-image) noise bump whose mapping offset is key-framed along the wind.
* **Foreground grass** — PolyHaven `grass_medium_01` LOD1/LOD2 clumps (assets, appended and
  kept in an off-scene collection) scattered by Geometry Nodes on the near bank (density
  5.5/m²), with random rotation/scale, instanced, realized and then deformed **in the node tree**
  every frame: per-vertex bend weight (baked as the `bendw` attribute, ≈ (z/h)^1.4) times a
  travelling wind field (3-D noise advected along the wind + a flutter sine), plus a static lean
  bias with the wind. The clump material gets a 42 % translucent mix so the low sun back-lights
  the blades.
* **Far shore** — a numpy-built height-field (shore ramp + undulating ridge + two distant hill
  bands, up to ~46 m at 2.6 km), ~700 PolyHaven fir / pine / fir-sapling LOD2 trees placed on the
  real terrain height, mossy rocks from `rock_moss_set_01` at both waterlines.
* **Atmosphere / post** — Cycles mist pass (start 5 m, depth 2500 m) screen-blended toward a warm
  haze colour for aerial perspective, then a small fog-glow glare; OIDN denoise.
* Render: Cycles, GPU (CUDA_VISIBLE_DEVICES=1), 10 samples, no adaptive sampling, volume step
  rate 4, volume bounces 0, max bounces 4. Frames are rendered by `render_frames.sh`
  (3 concurrent Blender processes, 80 frames each) into `out/frames/`, then
  `ffmpeg -framerate 24 -i out/frames/%04d.png -c:v libx264 -pix_fmt yuv420p out/video.mp4`.

## How I checked it

* Iterative still renders (`PREVIEW=1` mode / small test scripts) at 480×270 … 1280×720 after
  every change, viewed with the image tool: composition (horizon height, sun above the
  treeline, glitter column), exposure (several view transforms and exposures compared),
  clouds, grass and water.
* Geometry sanity: evaluated depsgraph poly counts per object, to catch GN graphs that silently
  dropped the input geometry (found and fixed) and hidden-object instancing that rendered nothing
  (found: `hide_render` on the source collections made GN instances invisible — the collections
  are now off-scene instead of hidden).
* Motion: rendered frames 1 / 120 / 240 at low res and measured the mean absolute difference per
  region — sky 9.9, water 10.2, grass 4.1 grey levels (and the diff image shows the clouds
  translated, the wave pattern travelling and the grass bending), so all three move
  independently and the camera is static.
* Final frames were inspected at 720p (e.g. 0038.png) and the encoded video was checked with
  ffprobe (1280×720, 24 fps, 240 frames, yuv420p).

## What is still wrong / limitations

* The clouds read as soft cream-coloured blobs: their cores are optically thin and lit almost
  uniformly by the low sun, so the self-shadowing gradient is weak and with the Standard view
  transform they clip towards white. More noise detail (higher density + smaller-scale noise) or
  a proper cloud-shaped SDF would give crisper, more structured volumes.
* Far-shore trees are visible as individual small silhouettes rather than a dense forest wall;
  20 m trees at 900 m are only ~25 px tall, and 700 instances were not enough to close the gaps.
* The foreground grass is a dark, slightly "straw-like" mat; the cards are seen edge-on at
  grazing angles and the density is not high enough for a continuous lawn. The transition from
  the grass band to the bare bank is visible as a line.
* Water is a geometric swell + procedural bump; there is no foam, no shore interaction, and the
  very near water (bottom of the frame) is hidden by the grass so the wave scale there is
  unverified.
* 10 samples + OIDN leaves some low-frequency blotches in the clouds and a slightly soft water
  surface; a longer render would clean this up.
