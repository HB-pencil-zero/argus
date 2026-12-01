# Sunset over a lake on a windy evening: notes

## What is in this folder
- `make_scene.py`: the whole pipeline (Blender 4.5 Cycles, run headless).
  - `blender -b -P make_scene.py -- build` builds everything procedurally and saves `out/scene.blend`
  - `blender -b -P make_scene.py -- render S E` renders frames S..E into `out/frames/####.png` (can resume; skips existing frames)
  - `blender -b -P make_scene.py -- test F pct spp` renders one test frame
  - `python make_scene.py video` runs ffmpeg (libx264, yuv420p, crf 17) to make `out/video.mp4`
- `render_all.sh`: starts 4 render workers (frames 1-60 / 61-120 / 121-180 / 181-240) on the one GPU. Scene
  evaluation per frame (grass geometry nodes, ocean FFT) runs on the CPU, so running several workers keeps the GPU busy.
- `render_test.sh`: rebuild, render a test frame, and make a small jpg to look at.
- `out/scene.blend`, `out/frames/0001..0240.png` (1280x720, 24 fps), `out/video.mp4` (10 s).

## Scene
- **Camera**: fixed, 2.8 m above the water on a grassy bank, 26 mm lens, looking across the lake to the west, tilted
  up by 2.5 degrees.
- **Sky and sun**: Nishita physical sky with the sun 3.0 degrees above the horizon (azimuth 9 degrees right of the
  view axis), with dust raised for an orange sunset. A sun lamp is set to exactly the same direction (angular size
  0.75 degrees, warm colour). It lights the scene, the clouds and the glitter path on the water. Camera rays see the
  Nishita sky with its sun disc; all other rays see the sky without the disc, so the sun is not counted twice.
  The Nishita `sun_rotation` sign was checked with a test render: the disc and the lamp's glitter path line up.
- **Wind**: one set of constants at the top of the script drives everything. The wind blows left to right
  (-18 degrees, slightly towards the camera), 7 m/s at the surface and 30 m/s at cloud height (veered by 8 degrees).
- **Clouds (real 3D volumes)**: 7 cloud-bank box domains (bases at 1.9 to 3.0 km height, tops up to about 4 km, centres 6 to 30 km away). Each has a
  Principled Volume whose density is a procedural 3D field in object space:
  - large-scale coverage noise, plus 4D fBm billows whose W changes over time, so the cells slowly morph
  - a vertical profile (flat base, domed tops) and a soft fade at the box edges

  The objects move with the upper wind (keyframed, linear), so the clouds really drift across the sky. Ray-march step
  sizes are set per object from distance (about 30 m near, larger far away); this uses the fact that Cycles takes
  1/10 of the bounding size as the base step for procedural volumes.
- **Water**: a camera-centred polar grid (about 0.5 M vertices, dense near the camera) with Blender's Ocean modifier
  in displace mode:
  - JONSWAP spectrum with a short fetch (lake, not sea), wind speed 7 m/s, wave direction = wind direction,
    alignment 0.55, choppiness 0.8; the ocean time is keyframed linearly, so the waves are a wind-driven spectrum
    evolving in time
  - geometry nodes store the rest position and fade the displacement out between 120 and 450 m, to avoid aliasing
    where the grid is coarser than the waves
  - water roughness grows with distance (0.04 to 0.16), standing in for ripples too small to resolve; this spreads
    the sun into a glitter path
- **Grass**: Poly Haven `grass_medium_01` (LOD1 clumps) and `grass_medium_02`. About 6.4 k clumps are scattered with
  numpy on a procedural bank, which is a heightfield with a wavy shoreline and the `brown_mud_leaves_01` texture.
  Geometry nodes instance and realize them, then bend every vertex with a wind model:
  - a cantilever bend whose offset grows with height² above the clump root, pointing along the wind direction
  - the bend strength comes from a gust field: 4D noise sampled at `root - wind*t`, so gust patches travel downwind
    across the meadow at 6 m/s ("frozen turbulence")
  - plus flutter with a phase per clump, whose amplitude rises in gusts
  - a vertical drop keeps the blade length roughly constant
- **Far shore**: a procedural hill heightfield 1 to 9 km away (with a promontory on the left), about 2.5 k instanced
  Poly Haven fir/pine trees (LOD2) along the shoreline, and distance-based aerial haze mixed into those materials.
- **Rocks**: a few `rock_moss_set_01` rocks along the near shoreline.
- **Render**: Cycles on the GPU (OptiX), 28 spp adaptive plus the OpenImageDenoise denoiser, AgX "Punchy" look,
  exposure -0.6.

## How I checked it
- Test renders at each step, looked at as small jpgs:
  - first version: too bright, metre-high ocean waves, flat "blob" clouds
  - then fixed the wave scale, cloud density field, exposure, hill height, and the clouds that hid the sun
  - found and fixed the Nishita sun-direction sign: at first the sky disc was mirrored to the wrong side of the view axis from the lamp and its glitter path
- Frame differences between consecutive final frames (frames 1 to 4): mean absolute change summed over RGB is about
  14/765 on the water, about 13 on the grass and about 1.5 in the sky. Water and grass change every frame; the
  clouds move slowly because they are kilometres away (30 m/s for 10 s = 300 m). Over the whole clip, frame 1 vs
  frame 240 differs by about 75/765 in the sky region, so the drift is clearly visible. The mean image brightness is
  stable at 104.8 to 105.3 across the clip (no exposure flicker).
- Contact sheet of final frames 1/80/160/240: the clouds have shifted to the right, and the water and grass
  differ from frame to frame.
- ffprobe on `out/video.mp4`: h264, 1280x720, yuv420p, 24 fps, 240 frames, 10.0 s.
- Rendering: 4 workers took about 64 min for 240 frames (about 60 s per frame per worker, while the GPU was shared
  with other jobs).

## What is still wrong / limitations
- The clouds have a "cauliflower" noise texture in places, and the large near cloud on the upper left is quite soft
  and smeary. The lighting on them reads as brownish-grey backlit cloud, but the bright "silver lining" and pink
  underside colours of a real sunset are weak.
- Only one volume bounce and a coarse ray-march step (needed for speed), so the cloud interiors are darker and
  flatter than real clouds.
- The cloud drift is slow on screen (realistic for clouds 3 to 30 km away, but less dramatic than a time-lapse).
- The foreground grass is mostly a dark backlit silhouette, so its wind motion is visible but low-contrast.
  There is no extra translucency tuning on the Poly Haven grass material.
- The grass wind is a kinematic model (bending driven by an advected gust field), not a physics simulation.
  The water is a spectral wave model (Ocean modifier), not a fluid simulation. The far trees do not move (they are
  more than 1 km away, so any sway would be under a pixel).
- Aerial perspective on the far shore is a shader fake (distance-based emission mix), not a real atmosphere volume.
- The low sample count plus the denoiser may show slight flicker/crawl in the grass and water glitter.
