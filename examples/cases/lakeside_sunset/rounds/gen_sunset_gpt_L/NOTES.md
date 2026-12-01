# Sunset lake — notes

## Deliverables and reproduction

The verified deliverables are `out/scene.blend`, `out/frames/0001.png` through `0240.png`, and `out/video.mp4`. The video is 1280 x 720, exactly 240 frames at 24 fps (10.000 seconds), H.264/libx264, yuv420p. It has no audio.

Run `__ARGUS_PYTHON__ make_scene.py` to build, render, encode, audit, and regenerate these notes. `--render-only` resumes complete PNGs; `--preview` produces a reduced-resolution preview; `--check-only` repeats verification. The two final render workers covered the beginning and second half concurrently. Temporary PNGs and configured caches use TMPDIR. The saved blend contains native animation and packed textures, not Python frame handlers or external simulation caches.

## Scene and motion

- Fixed 32 mm camera; a low emissive sun with matching warm directional lighting, a continuous sky gradient, distant ridges, and individual evergreen crowns.
- 35 heterogeneous cloud volumes. Each is a closed mesh containing procedurally eroded 3D density and a volume shader, with no surface shader or cloud image. Clouds translate with the wind direction by 32 m horizontally and 7.68 m in depth across the shot.
- A closed lake volume with transmission, Fresnel reflection (IOR 1.333), absorption, and a submerged bed. Two native Ocean modifiers evaluate wind-generated spectral displacement: a 100 m broad-wave field and 16 m short-wave field. Both use the 9 m/s mean westerly wind and advance in physical seconds. The surface is a perspective-adaptive mesh, not an animated image.
- 641 grass patches containing 29761 tapered blades, plus seed heads. Wind gusts advect through world coordinates. Squared wind speed drives damped elastic bending, integrated at 120 Hz with a 3-second pre-roll. The resulting response is baked to native shape-key animation, with zero deformation at the roots. All primary grass movement comes from this force response.
- Mossy shore stones use the provided Poly Haven rock_moss_set_01 model and packed textures. Other geometry is procedural. No outside visual assets were downloaded.

## Checks and visual revisions

Inspected my own initial preview: the sky was uniformly orange, cloud masses too smooth, and the grass too sparse. Corrected the world-coordinate gradient, eroded cloud density, varied cloud lobes, and increased vegetation density. A second inspection showed overly broad smooth water, so I added the smaller wind spectrum and a physically absorbing water volume. Inspected the final full-resolution start and midpoint frames and the completed contact sheet. The final image reads as a warm evening with cool upper sky, drifting clouds, rippling reflection, and foreground grass bending toward the right.

- Camera matrix maximum change: 0.00000000.
- Evaluated grass-root maximum displacement: 0.00000000 m.
- All 35 cloud materials connect only to the volume output: True.
- Missing external image files: 0 (textures are packed).
- Wave geometry changes at every sampled second; see `out/geometry_checks.json` for extrema, RMS heights, and changes.
- Every final PNG decodes at 1280 x 720. ffprobe confirms codec, pixel format, frame rate, frame count, and exact duration; see `out/frame_checks.json`.
- `out/contact_sheet.jpg` shows 12 moments spanning the entire clip.

Mean absolute adjacent-frame grayscale differences, in 8-bit levels, averaged within each second (seconds 1–10). Regions exclude the static distant terrain:

| Region | Values by second |
|---|---|
| sky | 0.1293, 0.1293, 0.1296, 0.1300, 0.1305, 0.1314, 0.1311, 0.1311, 0.1314, 0.1321 |
| water | 4.2091, 3.9019, 4.2573, 4.3079, 3.9416, 3.7184, 4.0434, 4.2008, 4.1542, 4.3432 |
| grass | 0.9111, 1.0466, 1.0540, 1.0452, 0.9148, 0.8831, 1.1869, 0.9565, 1.0786, 1.2012 |

## Remaining limitations

The scene is a stylized CG landscape: the distant ridge silhouettes and some cloud masses remain simpler than a photograph. Cloud density is advected without full atmospheric evolution during these ten seconds. Grass uses a reduced elastic model, not a full aerodynamic or inextensible-rod solver. Water uses nonbreaking spectral waves driven by the mean wind; it does not simulate instantaneous gust coupling, shoreline foam, splashes, or full Navier–Stokes flow. The sunset reflection intentionally clips to a bright glint. These are visible/physical limitations, not missing frames or substituted image motion.

## Skill-card accounting

| Card | Use and check |
|---|---|
| `rig-a-scanned-mesh-without-tearing` | Skipped: No reconstructed animal mesh or armature. No corresponding check was run. |
| `fur-as-hair-curves-carried-by-the-deformed-mesh` | Skipped: No animal fur; grass is rooted blade geometry. No corresponding check was run. |
| `jump-from-real-dog-mocap` | Skipped: No dog, jump, or mocap retargeting. No corresponding check was run. |
| `verify-contacts-numerically-and-repair-per-frame` | Adapted the numerical-contact principle to rooted vegetation. Evaluated grass roots at 11 timeline samples; maximum displacement was 0.00000000 m. No character IK or furniture repair was applicable. |
| `render-in-the-given-set` | Adapted GPU Cycles, denoising, explicit render settings, and two render workers sharing the assigned GPU. There was no supplied set camera; the newly built camera remains fixed. Used 96 samples and the requested 1280 x 720. All 240 PNGs passed size/readability checks. |
| `keep-the-dog-alive-every-second` | Adapted the per-second image-difference check to sky, water, and grass. Values are listed below. The dog-specific reference values and head-target requirements are inapplicable. |
| `head-moves-like-a-dog` | Skipped: No character head or gaze animation. No corresponding check was run. |
| `warm-cream-coat-with-strand-detail` | Skipped: No cream dog coat or dog reference photographs. No corresponding check was run. |
| `use-the-library-dog-eye` | Skipped: No eyes or character face. No corresponding check was run. |
| `face-structure-like-the-photos` | Skipped: No animal muzzle, nose, or mouth. No corresponding check was run. |
| `body-follows-the-head-no-stare` | Skipped: No character gaze or body performance. No corresponding check was run. |
| `check-the-face-against-the-photos` | Adapted iterative visual review and a 12-frame contact sheet. Inspected early and revised own renders, plus full-resolution start and midpoint frames. No animal faces or reference photographs are present. |
| `snow-is-3d-gaussians-on-real-supports` | Skipped: No snow or captured Gaussian scene. No corresponding check was run. |
| `deposit-mass-then-smooth-over-the-support` | Skipped: No deposited snow volume. No corresponding check was run. |
| `thin-snow-is-partial-coverage-not-grey-paint` | Skipped: No snow coverage transition. No corresponding check was run. |
| `shade-snow-with-the-captured-light` | Skipped: No snow or captured lighting to preserve. No corresponding check was run. |
| `falling-flakes-as-3d-particles-drawn-sparingly` | Skipped: No snowfall particles. No corresponding check was run. |
| `what-good-snow-looks-like-over-time` | Skipped: No snowfall timeline. No corresponding check was run. |
| `leak-proof-flip-setup-for-a-basin` | Skipped: No basin, faucet, inflow, drain, or bounded liquid filling. No corresponding check was run. |
| `materials-and-light-for-a-kitchen-sink` | Adapted water transmission 1, IOR 1.333, low roughness, depth absorption, Cycles denoising, and AgX. The water has a visible moving specular sunset reflection. Steel, countertop, sink HDRI, and visible basin-bottom checks do not apply. |
| `render-while-baking` | Adapted resumable frame output and two independent render workers. PNGs render to TMPDIR then are atomically renamed. There is no FLIP bake to overlap; the spectral waves evaluate directly. All 240 frames completed. |
| `tell-the-water-story-with-the-camera` | Skipped: The requested camera is fixed; this is a lake sunset, not a fill/drain shot. No corresponding check was run. |
| `what-good-sink-water-looks-like` | Skipped: Sink streams, splashes, rising levels, and draining vortices are not applicable. The lake uses native wind-driven FFT Ocean simulation rather than hand-keyed water or a moving image; a kilometer-scale FLIP basin was not appropriate. No corresponding check was run. |
