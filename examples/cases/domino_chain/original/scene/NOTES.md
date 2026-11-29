# Domino study — delivery notes

Delivered `out/video.mp4`, `out/scene.blend`, and all `out/frames/0001.png`–`0240.png`. The video is exactly 10 seconds, 24 fps, 1280 × 720, H.264 / yuv420p. It is silent.

## Scene and simulation

- 357 active Bullet rigid-body dominoes: a 307-piece, 3.5-turn spiral and two 25-piece branches. Ordinary pieces measure 50 × 25 × 8 mm and weigh 12 g. Two wider junction tiles physically strike both outgoing lanes.
- Only the first tile has an initial lean. No domino has an animation action or keyed rotation/position. The camera and focus target alone are animated.
- Normal Earth gravity, 12 substeps per frame, 30 solver iterations, 0.2 mm collision margins. The main line spans 8.595 m. Measured toppling arrivals progress monotonically from frame 3 to frame 226, averaging 0.925 m/s. Both branches propagate: frames 92–107 and 158–178. All 357 are toppled at frame 240.
- The last tile pushes a 20 mm steel marble. It travels 104.6 mm and finishes 25.6 mm inside the brass cup's mouth plane. The marble and cup use sphere and concave mesh collisions respectively.
- The baked rigid-body cache is embedded in the saved Blender file and was verified after reopening, including jumping directly to later frames. No external physics cache is needed. Temporary/cache configuration uses `$ARGUS_TMP/argus_v62_domino_r0`; no VDB, UNI, BPHYS, NPZ or fluid caches were written into this workspace.

## Assets, shading and camera

The only supplied asset was the explicitly permitted `blinds_4k.hdr`: audited as a 4096 × 2048 float HDR image, maximum radiance 15552 and mean 0.745. No mesh assets were supplied. All geometry is procedural, built in meters. Both the HDR and generated texture are packed in the blend.

Dominoes have beveled lacquer bodies, actual Boolean-engraved pip wells, recessed ivory inserts, and brass divider inlays. The walnut tabletop uses a nonrepeating 4096² procedural image with growth-ring curvature, pores, restrained knots and board variation, plus shader micro-bump and roughness. Layered cloth books, a pleated practical lamp, a distant console, notebook and pencil furnish the room.

The camera tracks the measured physical wave with a 44 mm lens, f/5.6 nine-blade depth of field and a 0.25-frame shutter. A gradual late arc reveals the marble entering the cup. Foreground domino rows provide parallax; the active contact region is the midground subject; books and the room recede behind it. Warm window/practical lighting contrasts with a cool return. Thin, noise-modulated 3D room atmosphere adds subtle depth without obvious fog blobs.

Final render: Cycles OPTIX, 128 samples, adaptive threshold 0.012, OPTIX denoising, AgX Medium High Contrast. Bounce limits include 32 transparent, 6 glossy, 8 transmission and 2 volume.

## Inspection and verification

Rendered four full-resolution diagnostic frames at 1, 80, 160 and 240, then performed two targeted refinement iterations. The first fixed misoriented pip inserts and the cup direction while opening up the framing. The second improved the grain texture, adjusted lighting and camera orbit, and made the cup entrance flush enough for the marble to enter. Earlier previews remain in `out/preview/iteration0/` and `iteration1/`.

Four GPU processes rendered separate frame ranges. A slow worker was stopped and its unfinished range redistributed; eight interrupted frames were subsequently repaired on another GPU. Every final PNG decoded successfully at the required dimensions. The MP4 was probed and fully decoded without errors. The scene was reopened and independently checked for 357 active/fallen dominoes, zero domino animation actions, a baked cache, and marble depth inside the cup.

`lookdev_inspect.py` on all 240 final frames reported:

- Mean luminance 105.5; contrast standard deviation 47.6.
- Maximum highlight clipping 0.07%; shadow crush 0.51%.
- Sharpness measure 68.5.
- Motion differences by timeline quarter: 37.104, 39.988, 41.407, 28.111; no static tail warning.
- No inspector warnings. Final grid and 1:1 crops were visually inspected, as were branch, late tracking, and finish frames.

Detailed evidence: `out/physics_report.json`, `delivery_validation.json`, `frame_validation.json`, `video_validation.json`, and `final_lookdev.json`.

## Remaining limitations and timing

The background books are simplified, and the practical lamp is mostly outside the tight tracking frame. Fast tracking and shallow focus intentionally soften some contact frames. Grazing lacquer reflections can form broad bright bands despite very little numerical clipping. The receiving cup's lower rim is slightly embedded in the tabletop to provide a flush entrance; a fully modeled recessed mounting would improve that contact detail. The grain is generated rather than photographed.

The full-sequence launch occurred roughly 23 minutes after starting, exceeding the requested 35% preview/preparation target of 20.3 minutes. The completed render, encode and validation nevertheless finished well inside the 58-minute hard limit, with more than 20 minutes remaining.

## Reproduction

The entire build, texture generation, physics bake, camera derivation, GPU rendering and encoding pipeline is in `make_scene.py`:

```bash
$ARGUS_BLENDER -b -t 8 -P make_scene.py -- --deliver
```

For rebuilding only, use `--build`. To render a saved scene range, open `out/scene.blend` and use `--render FIRST LAST`; `--preview 1 80 160 240` produces diagnostic frames. GPU workers use `CUDA_VISIBLE_DEVICES`.

## Repair & Measured Delta

This round targets F1. The supplied scene, packed HDR, 2.35 × 1.90 × 0.055 m tabletop, 887-object set, named collections and shader inputs were audited before editing. The only supplied external asset remains the named `blinds_4k.hdr`. Feedback images were inspected first.

Original-material, constant-albedo and constant-normal/roughness ablations were rendered at frames 1, 120 and 240 with copied materials. At frame 240, original versus constant-shading tabletop high-pass correlation was 0.982. Removing albedo variation reduced its standard deviation from 2.826 to 0.762 levels. The original material had zero anisotropy and no tangent connection. Frozen-camera AREA-light orbits were rendered at 25°, 95° and 165° for both materials.

The replacement uses one smooth, metre-valued deformation W, analytic spatial derivatives and normalized inverse-Jacobian longitudinal fibers. Unequal board cuts sample that common virtual log. Correlated growth radius drives chocolate-brown albedo, annual-growth variation, sparse pores, height and finish roughness. Signed RGB16 fibers are decoded through SCALE 2, ADD (-1,-1,-1), then OBJECT-to-WORLD VECTOR transform into Principled Tangent. Anisotropy is 0.55, metallic is zero, coat weight is 0.36 and coat roughness is 0.23. Growth-phase height feeds a 60 µm / 0.30-strength Bump beneath the coat. Coat Normal stays unconnected. No physical displacement was added.

Structural maps are 12288 × 10240, with 0.1913 × 0.1856 mm texel pitch. Camera-plane ray intersections measured a two-texel sampling target of 0.209–0.315 mm at sampled visible tabletop locations. All four maps and the HDR are packed in the blend. Initial excessive growth contours were reduced, pore relief softened, and longer grain curvature plus restrained longitudinal variation restored. Three look-development revisions and a final sampling comparison were inspected at full resolution. The 512-sample test removed the scattered reflection noise visible at lower sampling.

With final albedo, roughness, bump, camera and lights held fixed, toggling anisotropy changes more than two 8-bit channel levels in 46.4%, 16.1% and 90.1% of eroded visible-table pixels at frames 1, 120 and 240. Mean maximum-channel differences are 2.68, 1.51 and 11.54 levels. The mid-sequence camera receives a weaker directional reflection than the opening and final camera. This is a measured directional reflectance change, accompanied by the matched orbit images, beyond sharper color texture alone.

Exact fingerprints match all rigid-body and camera matrices at every one of 240 frames. Geometry, collision settings, object material assignments, lights, camera lens/DOF and every other material node graph also match. The original embedded Bullet bake is reused. Teal lacquer, red accents, white pips, contact geometry and camera timing remain preserved. AgX Medium High Contrast, motion blur, 32 transparent bounces, glossy/transmission/volume bounce settings and the existing 3D room atmosphere were retained. Final sampling was raised from 128 to 512 and the adaptive threshold tightened from 0.012 to 0.004.

Caches and large temporary working files use `$ARGUS_TMP/argus_v64_domino_r0_g0_g0`. No fluid, VDB, UNI, BPHYS or NPZ cache was written into this workspace. Four OPTIX workers render the complete sequence. GPU 1's slow diagnostic performance led to an asymmetric split of 78/6/78/78 frames across GPUs 0/1/2/3.

The final sequence was launched around 41 minutes into the round, exceeding the requested 35% preparation limit. This timing requirement was missed. The original embedded bake avoided a new physics bake. Remaining visual limitations include the simplified background and embedded cup rim already present in the supplied scene. The material implements a Principled anisotropic surface approximation. The model approximates grain-directed surface reflection with the Principled shader. The unchanged shallow focus softens the finest grain away from contact depth.

Reproduce the shading-only revision with `blender -b out/scene.blend -P make_scene.py -- --wood-upgrade`, then use `--deliver-saved`. The full procedural rebuild remains available through `--deliver`.
