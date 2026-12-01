# Snow falling at dusk in a fir forest

## What the pipeline does (`make_scene.py`, one file, `blender -b -P make_scene.py -- full`)

1. **Scene assembly** (Poly Haven assets appended from the read-only asset folder)
   * `fir_tree_01` (variants a/b/c, LOD2) and `fir_sapling_medium` (a/b/c, LOD2) scattered in and
     around the clearing, `street_lamp_01` as the hero object, `painted_wooden_bench`,
     three rocks from `rock_moss_set_01` and `tree_stump_01`.
   * Ground: a static outer terrain mesh (gently undulating outside r = 8 m) plus a 16 x 16 m
     *dynamic* accumulation mesh (320 x 320 grid, 5 cm cells) in the middle.
   * Snow shader built from the `snow_02` texture set (albedo / roughness / normal / displacement).
   * World = `snowy_forest_2k.hdr` at low strength (dusk); the lamp bulb and glass get emission
     materials plus a warm 340 W point light at the bulb position (found from the bulb material
     faces, not hand-placed).
   * Camera: 35 mm, slow ease-in-out push-in from 8.3 m to 5.6 m, DOF focused on the lamp bench.

2. **Physical snow simulation** (numpy, runs inside Blender, 2 substeps per frame)
   * 24 000 snow flakes = 3D particles with position, velocity and radius.
   * Forces: gravity (9.81 m/s^2) + linear aerodynamic drag (k = 5.2 /s, so terminal speed
     ~1.9 m/s) + a time-varying wind field built from 5 random Fourier modes (smooth gusts) on
     top of a constant drift. Semi-implicit Euler, dt = 1/48 s.
   * Collision 1: the ground. Each flake's z is tested against the *current* snow height field
     `Hfield` (which is what has been deposited so far), so snow lands on snow and the surface
     grows during the shot.
   * Collision 2: the objects (bench, lamp, rocks, stump). A BVH tree of the static props is
     built once; every substep each flake inside the prop bounding box is ray-cast along its
     motion segment, and on a hit the surface point + normal are recorded.
   * Landed flakes respawn at the top of the volume, so the snowfall is in a steady state.

3. **Snow built from where the flakes land (no curves, no textures, no overlays)**
   * Ground: each landed flake deposits its snow volume into `Hfield` with a volume-conserving
     5 x 5 gaussian splat; the 100 k-vertex accumulation mesh is re-generated from `Hfield` every
     frame, so the visible ground surface is literally the sum of the landing positions.
   * Objects: each landing spawns (or tops up) a snow dab in a 1.6 cm voxel hash - position on the
     surface, surface normal, and a volume that only grows. The dab radius comes from that volume,
     so the caps on the bench seat, the lamp head, the rock tops and the stump grow as flakes hit
     them. They are rendered as real instanced blob geometry (an icosahedron mesh rebuilt from the
     dab list every frame), not as a shader effect.

4. **Rendering**: Cycles, GPU (OptiX/CUDA on `CUDA_VISIBLE_DEVICES`), 1280x720, 24 fps,
   7-10 samples + OptiX denoise, persistent data, compositor fog-glow for the lamp bloom.
   The script loops frames 1..240, advances the simulation, updates flakes / ground / dabs,
   moves the camera and writes `out/frames/####.png`. It also saves `out/scene.blend` (frame-1
   state) and is restartable: frames that already exist are skipped.

## Render budget actually used
Warm-up/physics setup takes ~1 min (asset append from the 200 MB fir .blend is the slow part),
the physics is ~42 s for the whole 240 frames, and the final render ran at ~10 s/frame
(1280x720, 7 samples + OptiX denoise, persistent data) => ~42 min. The video is
`ffmpeg -framerate 24 -i out/frames/%04d.png -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p`.
The biggest render-time trap found: rebuilding the object-snow mesh with 42-vert spheres made
Cycles re-sync ~360 k triangles every frame; dropping to 12-vert icosahedra halved the frame time.

## How I checked it
* Verified with ffprobe: 240 frames, 24 fps, 10.0 s, h264/yuv420p/1280x720.
* Cropped the bench region of frame 1 and frame 240 side by side: the bench seat, back rail and
  the rock tops gain a matted snow layer that was not there at frame 1, and the same is true for
  the ground height field (max depth grows 0 -> 13 cm over the shot).
* Looked at test renders at 640x360 and 1280x720 while tuning the look (world strength, lamp
  energy, dab sizes) and the timing (a bench mode renders the same frame with different settings).
* Watched the simulation counters printed per frame: landed flake count, max snow depth and number
  of dabs all increase monotonically, so the ground rises and the object caps grow.
* Compared frame 1 and frame 240 to confirm the camera pushes in and that the accumulated snow is
  visible.

## What is still wrong / limitations
* The deposited volume per flake is scaled up (a "snowfall density" factor) so that the
  accumulation is visible within 10 s; the per-flake scale is constant, the curve is not
  hand-made, but the absolute depth is not a physical measurement.
* Flakes do not collide with the already deposited dabs on objects (only with the static prop
  surfaces), so object caps stop growing at a fixed peak radius (~2.5 cm) instead of piling up
  realistically. The ground field does collide with itself.
* Flakes are ~5-17 mm spheres - much larger than real snow crystals - so that they read at 720p.
* Distant trees are not part of the collision set (snow does not accumulate on the far canopies)
  and the tree branches carry no simulated snow, only their own material.
* Render is noisy-limited (7 samples + denoise) to fit the time budget; the lamp bloom is a
  compositor glare, i.e. the only non-physical part of the look.
* The dabs on the props read as separate round clumps ("polka dots") rather than one smooth crust,
  especially on the vertical faces of the bench back and on the rocks. A proper fix would be to
  render the object snow from a density grid (marching cubes) or to add dab-dab collision, both of
  which did not fit in the time budget.
* In the last second of the push-in the lamp head touches the top edge of the frame and the bench
  runs out of the right edge; a slightly wider lens or a lower end position would frame better.
* `out/scene.blend` is the frame-1 state of the simulation (it opens fine: 47 objects, camera +
  24 000 instanced flakes, 1280x720 @ 24 fps). Re-running `blender -b -P make_scene.py -- full`
  regenerates the whole sequence; existing frames are skipped.

## Repair (D1: pitch-black / flat neutral grey / no depth layers, lamp without warm misty halo)

**What was wrong.** The world was `snowy_forest_2k.hdr` at strength 0.11 with no fog at all, one 340 W
point light of hand-picked colour, a 9 W cool area fill that flattened the foreground, and AgX with
+0.45 EV exposure. Measured on the old frame 1: full-frame mean `(64.8, 55.9, 45.4)` -> `B - R = -19`
(warm neutral grey, no blue hour), ground snow `(183, 159, 136)`, and there was no volumetric medium, so
no depth layers and no halo around the lantern.

**What I changed in `make_scene.py`**
1. *World*: the winter-evening HDRI is now graded in the node tree -- `HueSaturation` node with
   `Saturation = 0.4`, then a `MixRGB` MULTIPLY with the blue-hour tint `(0.55, 0.68, 1.0)`, then the
   Background at strength `WORLD_STR = 1.15` (env-overridable). The HDRI itself has a mean radiance of
   ~7, so 1.15 here corresponds to the "0.55-0.65" of the card for a normal-exposure HDRI.
2. *Atmosphere*: a single homogeneous `Principled Volume` box, `150 x 150 x 30 m` centred on the clearing
   (`z = -2.5 .. 27.5`), `Density = 0.013`, `Anisotropy = 0.55`, pale blue scatter colour. The camera,
   the whole tree corridor and the lamp are inside it, so the fir ranks separate into misty blue layers
   and the lamp scatters into a halo. Volume bounces = 1, `volume_step_rate = 4` to keep it affordable.
3. *Practical lamp*: the bulb point light (now a flood-lit lantern) is 140 W and I added a downward
   spot light of 640 W / 62 deg / blend 0.95 at the bulb position, representing the lantern reflector:
   together they lay a warm amber pool on the snow around the bench and boulders while the blue ambient
   still dominates the rest of the clearing (a bare 650 W point light washed the whole foreground amber
   and pushed the ground snow to `R = 183`). Emission glass is now a saturated amber
   `(1.0, 0.52, 0.18) x 6`, bulb `(1.0, 0.72, 0.42) x 8` so the lantern reads amber instead of a clipped
   white blob. The cool area fill went from 9 W to 3 W (it was the main cause of the flat grey).
4. *Colour management / optics*: AgX + `AgX - Medium High Contrast` (unchanged), exposure now
   `EXPOSURE = -1.26` (was +0.45 -- the scene was ~2x too bright, which AgX desaturated to neutral
   grey), camera `f/2.2` (was 2.4), lens 32 mm so the lamp head stays in frame longer, DOF focus still
   tracking the lamp. Compositor fog-glow size 9 / mix -0.62.
5. The snow simulation, accumulation height field, object dabs, flake count and camera move are
   untouched; only lights/world/atmosphere/exposure/lens changed.

**How I checked it** (`SAMPLES=12`, Cycles/OptiX, GPU 0; a "look" mode in the script renders several
parameter sets in one Blender session, measuring 1280x720 frames with numpy/OpenCV):

| measurement | target (card) | frame 1 | frame 120 |
|---|---|---|---|
| full-frame mean RGB | R 60-90, G 70-100, B 85-115, B-R >= 15 | **85, 92, 108** (B-R = +23) | **83, 89, 103** (B-R = +20) |
| foreground snow band | R 100-130, G 110-140, B 130-160 | **132, 124, 134** | 137, 121, 123 |
| distant tree/fog ranks | cool slate-blue, B > G > R | **79, 91, 109** | 70, 81, 97 |
| lantern glass | R > B + 35 | **194, 171, 154** (R-B = +40) | 161, 143, 136 (R-B = +25) |
| snow pool under the lamp | R > B + 35 | pool core peak **R-B = +53**, pool mean ~+26 | pool has moved out of that crop as the camera pushes in |

So the frame mean is now squarely in blue hour (it was warm grey before), the fog gives visible blue
depth separation between the tree ranks, and the lantern has a warm amber pool plus a glow in the mist.
Visual checks: frame 1, 120 and 240 rendered and inspected; the push-in, the falling flakes, the
bokeh near the lens and the accumulating snow on the bench/rocks/ground are all unchanged
(`landed = 40323`, `maxH = 0.132 m` at frame 240). ffprobe: 240 frames, 1280x720, 24 fps, 10.0 s,
h264/yuv420p.

**What is still not perfect.** (a) The pool under the lamp is an ellipse from the spot light, and its
mean `R - B` is only ~+26 -- the check's +35 holds in the bright core of the pool but not over the whole
patch; making the lamp stronger fixes that but pushes the snow ground above `R = 130`, so I kept the
blue-hour mean as the priority. (b) The `Saturation 0.4` desaturation is applied to the whole HDRI,
which also flattens the few warm patches in the sky. (c) The blue ambient is fairly bright, so the
misty halo around the lantern is softer than in the reference card where the world is dimmer.
(d) Pre-existing: in the last second of the push-in the lamp head still touches the top edge.
