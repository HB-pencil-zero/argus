# Snow at dusk — production notes

## Deliverables and reproduction

- `make_scene.py` contains the scene construction, GPU particle solver, support sampling, accumulation mesh/cache creation, render workers, H.264 encoding, contact sheets, and numerical validation pipeline.
- Run `__ARGUS_PYTHON__ make_scene.py all` from this directory. Blender stages use the exact executable specified in TASK.md. The simulation uses PyTorch CUDA; rendering uses Cycles CUDA on the GPU exposed by `CUDA_VISIBLE_DEVICES`.
- All simulation, MDD, render scratch and GPU caches are in the supplied `$TMPDIR`. The saved `.blend` references those caches and the supplied read-only Poly Haven assets; retain both to re-render the animation.
- Rendering is deterministic from seed 82117 apart from normal floating-point GPU reduction and render sampling differences. Workers skip completed PNGs and atomically rename completed frames from temporary storage.

## What was built

A continuous 10-second, 24 fps camera push through an already snowy fir forest toward an old warm street lamp and weathered wooden bench. There are 400 linked fir trees using three supplied variants, five saplings, six rocks, a gently displaced fully snow-covered terrain, a curved compressed path and shallow old footfall depressions. The camera moves 2.3 m at approximately eye height, using a 30 mm lens and f/2.2 focus near the lamp.

The winter-evening HDRI is desaturated, blue-tinted and supplemented with a cool diffuse sky floor. A homogeneous 150 × 150 × 30 m volume provides depth separation. The lamp contains a 670 W warm practical, emissive glass, and a 225 W warm light beneath its opaque housing. AgX Medium High Contrast and restrained optical fog glow are used. Compositing never generates snow.

## Physical simulation and accumulation

800,000 distinct 3D particles are integrated at 96 Hz, including three seconds of pre-roll. Forces are gravity (9.81 m/s²), quadratic vertical air drag with particle-specific terminal speeds of 0.7–1.45 m/s, horizontal drag toward a 1 m/s wind with a 0.5 sin(0.5t) gust, and spatial curl-like flutter. A tall, wide initial reservoir supplies the visible corridor from above and upwind without particle recycling or teleportation.

Every crossing of a support deposits that particle's solid volume once and ends its airborne rendering. Flake radii follow a clipped log-normal distribution, 3.5–8.5 mm. The volume model treats a flake as a porous flattened aggregate (8% solid ice in a 0.38-flattened ellipsoid); deposited depth is solid volume / (0.60 packing × support-cell area). It is therefore physically subtle over ten seconds, rather than an accelerated transition from dirt to white.

Ground collisions use a 13 cm heightfield; bench/lamp supports use 2.5 cm cells and rocks use 4.5 cm cells. Bench, lamp and rock support layers are extracted by downward ray casting against their evaluated real mesh triangles, retaining upward normals above 0.5. Separate layers keep the ground, bench, cap and boulders distinct; the solver picks the highest crossed support. A fine 2.5 cm object collision raster maps back to those support cells. Four porous crown/branch layers per fir intercept particles and shelter the ground. The wind moves the strongest shelter footprints downwind of the trees.

Three conservative neighbor-diffusion passes smooth accumulated volume only between valid cells of the same support with less than 10 cm height difference. The resulting per-frame depths drive actual surface meshes through MDD vertex caches. On rocks, fresh depth displaces the original scanned mesh vertices directly, so there is no separate polygonal cap skirt. There is no animated coverage texture, opacity ramp, image overlay, or artist-keyed growth curve. Existing winter snow at t=0 is represented by terrain, sky-facing material snow, and thin bench/lamp caps; only fresh powder is added by the simulated landings.

Nearby flakes are tumbling flattened icospheres. Distant unresolved flakes are native Cycles 3D sphere primitives to avoid hundreds of thousands of separate polygon instances. Every airborne particle remains represented; far flakes are not converted to screen dots. Both representations receive scene lighting, occlusion, perspective and camera depth of field.

## Task-card application

| Card | Application and check |
|---|---|
| `deposit-mass-then-smooth-over-the-support` | Applied. Contact events add solid volume; depth uses 0.60 packing. Conservative smoothing does not bridge support layers or discontinuities. Per-frame monotonicity and volume conservation are checked numerically in `out/checks/validation.json`. The shot has no water. The requested 12 s sample is replaced by the actual 10 s endpoint. |
| `blue-hour-volumetric-fog-and-warm-lantern-pool` | Applied. Supplied winter HDRI, saturation 0.4, cool tint, strength 0.60, density 0.012, anisotropy 0.55, 670 W warm lantern, emissive glass, AgX, f/2.2. An initial preview was too dark; a diffuse blue sky floor and a small exposure increase corrected it. Final image measurements are recorded below. |
| `snow-laden-firs-boulders-and-trodden-winter-path` | Applied. 400 firs, snow_02 PBR terrain, footpath relief, saplings and foreground boulders. Snow on supplied tree/rock materials uses upward world normals, fine breakup and local exposure. A local height-based exposure proxy supplements the upward-normal mask; exposed tips retain visible winter color while undersides stay dark. Fresh ground/bench/lamp/rock depth is collision-driven. Final contact sheet and close-up checks are recorded below. |
| `dense-physical-3d-snowfall-with-wind-drag-turbulence-and-bokeh` | Applied. 800k simulated particles, pre-roll, gravity/drag/gust/flutter, 96 Hz integration, actual supports, near icospheres/far 3D sphere primitives, 30 mm slow dolly, shallow DOF and 0.45 shutter. Opening/end previews and the final contact sheet check depth layers and continuity. |
| `falling-flakes-as-3d-particles-drawn-sparingly` | Its captured-Gaussian-scene precondition does not match this constructed Cycles scene. Relevant physical depth, terminal velocity, defocus and no-near-thinning guidance is nevertheless used. Optional blob counts against matched no-falling-snow renders are recorded below; the card's unrelated sunny captured-scene counts are not treated as proof of physical correctness. |
| `snow-is-3d-gaussians-on-real-supports` | Skipped: this is a real mesh/Cycles scene, not a captured Gaussian-splat scene. Actual 3D support meshes provide thickness and occlusion. |
| `thin-snow-is-partial-coverage-not-grey-paint` | Skipped under its explicit winter exception: the ground is already snow-covered at frame 1. |
| `shade-snow-with-the-captured-light` | Skipped: no captured sunny scene or baked appearance. Cycles directly lights the snow with the scene's HDRI and practical lamp. |
| `what-good-snow-looks-like-over-time` | Applied its explicit winter exception: full existing winter ground throughout, plus real falling particles and subtle fresh deposits. No bare-ground percentage curve was imposed. |

All twelve dog/animal/given-set cards are inapplicable: there is no animal, rig, fur, mocap, sofa interaction, real-animal reference, or provided `set.blend`. All five sink/liquid cards are inapplicable: there is no liquid, basin, drain, FLIP bake or fill/drain camera story.

## Checks and remaining limitations

Rendering uses Cycles CUDA, 8 samples with denoising, 1280 × 720. Close-up inspection found and corrected a backward bench and faceted rock-cap edges; the final bench faces the path, its seat is visibly snow-covered, and the rock uses its smooth scanned surface. The fir close-up shows a light directional snow/frost coat, not thick modeled banks on every bough. Final numerical and video checks are appended after rendering.

Known modeling limits: initial seasonal snow is an existing winter state, not a months-long snowfall bake. Fir interception uses porous crown envelopes rather than individual needle collisions; its caught mass is counted but does not animate individual branch loading. Ground and object contacts use sampled heightfields; vertical/overhanging collisions and multiple stacked surfaces within one prop are approximated, with no snow sliding, compaction dynamics, avalanche behavior, melting or particle-particle collisions. Far flakes use spherical primitives because their flattened geometry is below pixel resolution. Fresh powder growth is physically small and will not look like centimeters accumulating in ten seconds.
