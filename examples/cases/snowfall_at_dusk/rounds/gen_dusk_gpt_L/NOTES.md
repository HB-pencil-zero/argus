# Dusk snowfall — production and checks

## Delivery

- `make_scene.py` is the entire reproducible pipeline: scene assembly, simulation, animation baking, Cycles rendering, H.264 encoding, and output validation.
- `out/scene.blend` contains the complete animation, all simulated coordinates and snow meshes, packed asset textures/HDRI, and a text copy of the pipeline.
- `out/frames/0001.png` through `0240.png`: 1280 × 720, 24 fps.
- `out/video.mp4`: 10 seconds, libx264, yuv420p. Completed and validated within the 150-minute budget.
- Supplementary evidence: `out/simulation.json`, `out/physics_checks.json`, `out/validation.json`, and `out/contact_sheet.jpg`.

Rebuild: `__ARGUS_PYTHON__ make_scene.py`. Render a range: `__ARGUS_PYTHON__ make_scene.py --stage render --start 1 --end 240`. Existing final frames are skipped; a new build clears old final frames. Frame writes use temporary PNGs in `$TMPDIR` followed by atomic rename. Individual Blender stages can also run with the specified Blender binary and `-b -P make_scene.py -- --stage ...`.

## Scene and look

The supplied Poly Haven fir trees, fir saplings, weathered wooden bench, old street lamp, mossy rocks, and stump form a clearing. The supplied snowy-forest HDRI is cooled and dimmed for dusk. Warm physically placed lights illuminate the lamp and the ground beneath it; a low-density world-space volume gives the lantern a restrained halo. Ground and snow have microrelief. AgX, GPU Cycles, 64 samples, adaptive sampling, denoising. The camera makes a continuous 1.977 m dolly with a fixed 43 mm lens, moderate depth of field, and no cuts.

I inspected my rendered previews and full-resolution frames. First pass exposed an unsuitable city skyline in the winter-evening HDRI, sparse tiny flakes, spiky narrow-surface deposits, and an ambiguous bench orientation. I switched to the supplied snowy-forest HDRI, rendered the bench from both sides to confirm its front, conserved and smoothed landing volume across connected surfaces, closed the deposit meshes down to their supports, and increased the actual simulated particle count. The second full-resolution pass has a visible snow-covered seat, readable fir silhouettes, warm lamp light, blue snow shadows, and falling flakes at several depths.

## Physical snow method

This is a custom Lagrangian particle simulation, not a coverage curve, texture animation, image overlay, or an artistic blend between snowfall states.

- Deterministic random seed 41283; 104,000 persistent world-space particles.
- Acceleration is gravity (9.81 m/s²), aerodynamic relaxation toward a slowly changing common wind, and small per-particle lateral flutter forces. Terminal speeds vary with particle size.
- Log-normal aggregate radii, median 7 mm, clamped to 2–14 mm. A simulated parcel represents three flakes for mass accounting; every airborne parcel is rendered as real 3D instanced geometry.
- A 300-second simulation pre-roll makes the starting snow cover. The visible ten seconds continue that same simulation; the shot intentionally starts during an established snowfall.
- Pre-roll integrates at 12 Hz, the shot at 72 Hz. New parcels enter the top of the volume after landing or leaving its boundaries. There is no in-frame emitter plane.
- Collision supports are sampled by downward BVH rays from the actual transformed prop and tree meshes. Fir alpha textures are checked to reject transparent card margins. Upward surfaces only. Ground is a separate layer, so the bench and trees shelter it.
- Prop grids are 1 cm at the bench and 3.5 cm elsewhere; fir grids are 12 cm, and the terrain grid is 7.5 cm. A descending crossing against support plus existing deposit stops the falling parcel and transfers its volume exactly once.
- Volume equals sphere volume × parcel multiplicity ÷ packing fraction (0.6). Deposition is distributed only to neighbouring cells on the same support and nearby support height.
- Positive, mass-conserving diffusion reconstructs continuous snow depths from those landings. It cannot bridge between the bench and ground. There is no target depth, coverage-time function, or animated snow material.
- Geometry states are baked to absolute shape keys for portability: airborne positions every frame; accumulation every six frames, linearly interpolated between simulated states. These keys store simulation results, not hand-authored animation.

Recorded particle-landed bulk volume is 30.707816 m³ at frame 1 and 31.750392 m³ at frame 240 across the entire simulation footprint, including pre-roll. The maximum recorded difference from accumulated cell volume is 0.000004213 m³ (floating-point error). Landing count rises from 2,184,208 to 2,258,471. Mean final depth on valid supports is 22.74 mm on the ground, 28.71 mm on the bench, 25.97 mm on the lamp, and 19.24 mm on the stump. This is ongoing snowfall, so growth during these ten seconds is subtle rather than an implausibly rapid bare-ground-to-deep-snow transition.

## Checks and measured results

The simulation cache has 240 airborne position states and 41 deposited-surface states per surface. Numerical inspection of all deposited keys gives a minimum depth change of −5.96 × 10⁻⁸ m (single-precision rounding; no meaningful snow loss). Median downward velocity is 1.16998 m/s and median horizontal speed is 0.26375 m/s between cached frames 101–102, excluding respawns.

All 240 final PNGs decoded successfully at 1280 × 720. No repeated consecutive frames. ffprobe verifies H.264, yuv420p, 24/1 fps, 240 frames, and a duration of exactly 10.000 seconds. Encoding uses libx264 CRF 18 and fast-start MP4.

Mean absolute grayscale frame differences per second (320 × 180 diagnostic, seconds 1–10): `[2.709, 2.772, 2.78, 2.908, 2.932, 2.954, 2.809, 2.7, 2.729, 2.776]`. Snow remains in motion in every second; the dog-performance thresholds do not apply.

White fraction in the bottom 38% at the opening and each second through 10 s (HSV V > 200, S < 40): `[0.00017, 0.00018, 0.00022, 0.00019, 0.00015, 0.00029, 0.00024, 0.0002, 0.00029, 0.00021, 0.00021]`. This bright neutral-white metric is intentionally low for blue dusk lighting, and the shot begins with simulated pre-existing snow. The maximum one-second increase is 0.00014; no bare-to-white coverage jump is present.

Bright connected flake blobs in the upper 55%, compared to separately rendered same-camera images with only airborne flakes hidden (difference > 25 grayscale levels):

| Time | All detected blobs | Area > 9 pixels |
|---|---:|---:|
| 2 s | 2481 | 151 |
| 5 s | 2528 | 184 |
| 8 s | 2414 | 191 |

The total count meets the card's ≥2,000 comparison at the tested times. The ≥700 large-blob daylight reference is **not met**: physically lit dusk flakes produce fewer large bright regions. They remain conspicuous in the actual renders without artificial emission or a screen overlay. Grain and denoising make connected-component counts approximate rather than a literal particle count.

The 12-frame contact sheet samples the whole shot. Earlier close-ups and full-resolution samples were also inspected during production. Final contact-sheet review: inspected all twelve sampled moments after rendering. The lamp and bench remain in frame, camera scale changes smoothly, snow is visible throughout, and settled snow remains fixed to its supports. Blue ambient shadows and the warm lamp pool remain stable. Remaining canopy angularity, some rounded near flakes, and local trim-pile exaggeration are documented below.


## Skill-card ledger

Every card supplied in `TASK.md` is accounted for below. Those learned on a different scene are adapted only where appropriate; their daylight or dog-specific numeric targets are not silently represented as passes for this dusk forest.

| Card | Use and check |
|---|---|
| `rig-a-scanned-mesh-without-tearing` | Not used: no rigged animal or deforming scanned character. Check not applicable. |
| `fur-as-hair-curves-carried-by-the-deformed-mesh` | Not used: no fur. Check not applicable. |
| `jump-from-real-dog-mocap` | Not used: no dog or jump. No library mocap accessed. |
| `verify-contacts-numerically-and-repair-per-frame` | Principle adapted: snow contact comes from collision supports; deposited depths and monotonicity checked numerically. No IK or paw repair is relevant. |
| `render-in-the-given-set` | Adapted GPU Cycles, 64 samples, denoising, explicit render settings, frame ranges, skip-existing frames. No provided set/camera existed; task resolution is 1280 × 720. Final frame/codec checks reported above. |
| `keep-the-dog-alive-every-second` | Animal performance rules skipped. Per-second image differences are still recorded as a useful temporal diagnostic; the dog thresholds do not apply. |
| `head-moves-like-a-dog` | Not used: no head/neck animation. Check not applicable. |
| `warm-cream-coat-with-strand-detail` | Not used: no coat or reference dog. Check not applicable. |
| `use-the-library-dog-eye` | Not used: no eyes. No eye resource accessed. |
| `face-structure-like-the-photos` | Not used: no animal face. Check not applicable. |
| `body-follows-the-head-no-stare` | Not used: no animal. Check not applicable. |
| `check-the-face-against-the-photos` | Character-specific procedure skipped; adapted iterative visual inspection and full-shot contact-sheet review. First/second pass findings are documented above. No reference animal images accessed. |
| `snow-is-3d-gaussians-on-real-supports` | Adapted to mesh/Cycles rendering: world-space supports from actual geometry, upward-normal tests, separate ground/object layers, and real thickness. No image-depth collision and no screen-space snow. First and last camera positions confirm snow stays attached during the push-in. Gaussian rendering and water exclusions are inapplicable. |
| `deposit-mass-then-smooth-over-the-support` | Used: actual falling-particle landing counts, conserved volume, packing fraction, and support-connected positive diffusion. Conservation and monotonicity results above; shadows under the bench/trees and deposition on prop tops inspected. |
| `thin-snow-is-partial-coverage-not-grey-paint` | Partially adapted: stable world-space geometry with opaque snow, dark sheltered regions, no alpha fade or procedural coverage noise. The visible shot starts after physical pre-roll, so the teacher's bare-paving/30%-coverage stage is not shown. No claim to pass that different timeline. |
| `shade-snow-with-the-captured-light` | Adapted intent: Cycles directly lights real snow with blue dusk illumination, warm lamp light, and geometric shadows. No captured Gaussian colour sampling or per-cell colour ramp is needed. Visual check: warm pool and blue shaded snow remain distinct. |
| `falling-flakes-as-3d-particles-drawn-sparingly` | Used gravity/drag/wind/flutter, perspective size, real defocus, all near and far simulated parcels rendered. Counts at 2/5/8 s reported above. Larger aggregate sizes fit this dense forest snowfall. No artificial image-space energy compensation and no motion-blur streaks. The teacher's daylight blob targets are reported as a comparison, not assumed to be met. |
| `what-good-snow-looks-like-over-time` | Adapted natural depth, visible snowfall throughout, sheltered supports, stable illumination, continuous physical deposition, and per-second diagnostics. Deliberately no 12-second bare-to-white transition: task is a ten-second dusk storm already in progress. Thus the 0.65–0.85 white-fraction endpoint is not an applicable target. |
| `leak-proof-flip-setup-for-a-basin` | Not used: snow particles, no liquid basin. Check not applicable. |
| `materials-and-light-for-a-kitchen-sink` | Sink-specific materials skipped. General Cycles/AgX ideas used through the render setup; snow and weathered wood are the relevant materials. |
| `render-while-baking` | Adapted restart-safe per-frame writes and independent render ranges. Simulation was much faster than rendering, so it finished before final rendering; no FLIP/cache-following workers were needed. |
| `tell-the-water-story-with-the-camera` | Water-specific two-shot structure skipped. The requested single slow push-in keeps snow, lamp, and bench legible throughout. |
| `what-good-sink-water-looks-like` | Not used: no water. Its general insistence on real simulation is satisfied by gravity/wind particles and landing-driven volume, not FLIP. |

## Remaining limitations

- Support grids approximate full mesh collision. Each prop/tree stores its upper visible support per XY column, with the ground in a separate layer; fine stacked twig surfaces and vertical impacts are simplified. This is not full rigid-body collision per snow crystal.
- The coarser fir deposition grid can leave some angular snowy patches high in the canopy. The bench and foreground use much finer grids and smoothed edges.
- Snowflakes are small faceted aggregate instances, not resolved six-arm crystals; some close flakes look round because of defocus. There is no explicit motion blur. All flake movement and perspective are real 3D.
- Tiny isolated bench-trim support cells can retain exaggerated local piles (numerical maximum 21.3 cm; valid-support mean 2.87 cm), because this model does not avalanche their excess onto lower surfaces. The seat itself reads as a shallow smooth cover in the render.
- No melting, compression evolution, sliding avalanches, or flake–flake collisions. Constant packing and a short ten-second continuation are appropriate approximations here.
- A background HDRI supplements the modelled forest and does not have geometric parallax. The bench, lamp, ground, rocks, nearby trees, and every snow particle do.
- The large absolute-key particle cache is a portability tradeoff: the blend is larger than a procedural-only scene, but it opens and renders without re-simulation or auto-run handlers.
