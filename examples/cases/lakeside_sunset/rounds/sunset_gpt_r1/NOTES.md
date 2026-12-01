# Wind at the last light

## Deliverables and reproduction

The pipeline is `make_scene.py`. Run `__ARGUS_PYTHON__ make_scene.py` to rebuild the scene, render all 240 frames with two GPU workers, encode H.264, and measure the result. `--skip-build` resumes rendering from the saved scene; existing numbered frames are skipped. Temporary render files use `$TMPDIR` and are atomically moved to their final names.

The fixed 32 mm camera overlooks a wide lake at sunset. The scene uses Poly Haven `grass_medium_02` clumps and `island_tree_01`, procedural terrain and distant wooded ridges. Asset textures are packed into the blend. No image animation, sky photograph, screen-space water warp, or moving camera is used.

## Applicable task cards

### horizon-sunset-sky-with-split-glint-and-cloud-underlighting

Applied Nishita at 2.1° elevation, dust 2.4, ozone 1.2, diffuse world strength 0.35, camera strength 0.28 and reflection strength 0.16, and camera-ray separation of the solar disc. The warm 3.0-strength main sun is excluded from glossy rays and explicitly light-linked away from the lake. A separate glint sun and a 5.0-strength amber light below the horizon (linked to the cloud volume) provide separate controls. AgX Medium High Contrast, exposure −0.35. The nominal glint strength 0.82 made a white stripe in this Blender build, so a measured 0.008 was used instead; this was a deliberate image-based adjustment to satisfy the card’s clipping check. Nishita rotation is 10°, aligned to lamp azimuth 80° because their rotation conventions differ. Final frame 1: sky mean RGB (185.05, 154.70, 133.95); water V > 220 = 37.79%; white clipping = 0.0178%.

### drifting-3d-stratocumulus-volume-layer

Applied a 30 km × 19.4 km × 1.6 km volume spanning 1.3–2.9 km altitude. Density combines 4D noise at 1/2500 m and 1/420 m, seven-octave primary detail, vertical squashing, rounded-top threshold shaping, a flattened lower profile, and smooth boundary fades. White scattering, anisotropy 0.35, six volume bounces. The 3D field translates at (22, 5, 0) m/s with slow W evolution; it is not a flat surface or image. The cloud material step rate is 0.25 and scene step rate 1, with 1,024 maximum steps. Start/middle/end previews were inspected: banks drift horizontally and evolve slowly, with amber undersides, dark blue-grey bellies, and no rectangular volume boundary. The nominal ≤2 s/frame benchmark was not achieved: 40-sample consecutive previews took about 13–16 s/frame on the shared assigned GPU, still fitting the total budget with two workers.

### wind-driven-ocean-ripples-swaying-shore-tree-and-gusty-meadow

Applied Blender Ocean JONSWAP, 9 m/s wind, 70 m spatial repeat, resolution 10, choppiness 0.9, finite depth 18 m, and linear physical time over the shot, with wave scale 0.18 to keep the short wind waves lake-sized. A dense perspective-adaptive mesh samples the displaced surface. Small animated world-space bump ripples and travelling roughness patches add capillary ripples and cat's paws. Water base is (0.006, 0.012, 0.014), IOR 1.333.

The irregular foreground bank carries 3,945 instanced Poly Haven grass clumps at roughly 14 clumps/m² in the camera frustum. Grass bend is weighted quadratically from pinned roots. A common travelling 4D gust field advects at (4.5, 1, 0) m/s, plus 1.4 and 3.1 rad/s elastic sway. It drives instance lean and the shoreline tree's height-weighted branch bend; the tree also has fine leaf flutter. Rooted seed stalks add thin moving silhouettes. Three atmospheric ridgelines form the far shore. The shoreline sits about 42% from the bottom, and the bank occupies roughly the bottom 23%. The native scene audit confirms that the camera matrix is identical at frames 1, 120 and 240. Mean sampled geometry displacement from frame 1 to 120 / 240: lake 7.50 / 7.89 cm; tree 1.97 / 1.36 cm in local coordinates; seed stalks 2.06 / 2.47 cm. Regional image-motion checks are performed on the final 240 frames.

### Applicability of other cards

Animal, character-reference, captured Gaussian-splat snow, falling snow, and basin fill/drain cards do not match this scene and are skipped. The broad “any liquid shot” wording of `what-good-sink-water-looks-like` is handled through the task's more specific lake/Ocean card: this is an open wind-wave lake, with no faucet, container, filling level, or drain. The water uses an actual wind-spectrum Ocean calculation rather than hand-keyed planes or shape keys. A whole-lake FLIP basin simulation would not implement the specified JONSWAP lake method.

## Validation and remaining limitations

The first preview was inspected and revised: Nishita azimuth initially hid the sun; cloud coverage was too continuous; wave height was too large. The second pass corrected azimuth, separated cloud banks and reduced wave scale. Subsequent image-based passes reduced sky reflection intensity and the glint light until the reflection was golden and broken, without a solid clipped-white stripe. The actual final frame 1 is slightly different from the earlier lighting preview: sky mean RGB (185.05, 154.70, 133.95), water bright fraction 37.79%, white-clipped fraction 0.0178%.

A close-up five-frame sheet (`out/checks/early_motion_sheet.jpg`) at frames 1, 12, 24, 36 and 48 was inspected for tree, water and meadow. Wave crests and glints change, leaf silhouettes move, and the grass bends with rooted bases. Over the first 36 frames, mean adjacent-frame grey differences were sky 0.207, lake 3.991, grass 1.895 and tree 6.431 (8-bit levels); every adjacent pair changed in every ROI. The whole-shot metrics and video metadata are recorded below.

Remaining visual limitations: this is a procedural landscape rather than a matched photographic location. The far shore is deliberately simplified; the brightest glints still form a narrow vertical sun path, though it breaks across the waves and stays within the clipping threshold. Clouds are true scattering volumes but remain somewhat soft at this sampling/denoising budget. Vegetation uses a shared prescribed travelling wind field and elastic bending, not a full aerodynamic foliage solver. No audio was requested or added.


## Final delivery checks

- Exactly 240 consecutively named PNGs (`0001.png`–`0240.png`), all 1280 × 720, all with distinct SHA-256 hashes.
- MP4: H.264/libx264, yuv420p, 24/1 fps, 240 frames, 10.000000 seconds. Full video decode completed with no errors.
- The 12-frame full-shot contact sheet was inspected. The camera and far shore stay fixed; cloud banks drift and change shape slowly; the sun path changes with the wind waves; meadow stems and tree foliage move throughout.
- Scene audit confirms packed assets, a real Principled Volume with no cloud surface shader, a JONSWAP Ocean modifier, and invariant camera transforms.
- Maximum full-frame white clipping across ALL 240 frames: 0.0229% (frame 22), well below 0.3%.
- Render timing: mean 10.48 s/frame per worker, median 10.75 s/frame. Two workers shared the assigned GPU. All work finished within the approximately 150-minute budget.

Lighting checks use a clear sky ROI away from the tree and a lake ROI above the foreground.

| Frame | Sky mean RGB | Water V > 220 | Clipped white | Foreground mean V |
|---|---|---:|---:|---:|
| 1 | 185.05, 154.70, 133.95 | 37.79% | 0.0178% | 18.61 |
| 120 | 185.86, 155.39, 134.55 | 36.11% | 0.0216% | 18.70 |
| 240 | 186.56, 155.95, 135.02 | 37.94% | 0.0179% | 18.69 |

The sky remains R > G > B; its red mean is about 0–1.6 levels above the approximate card range at the later frames. Water brightness and foreground brightness meet their target ranges.

Motion is measured over all 239 adjacent frame pairs; Farnebäck optical flow is sampled every 12 frames. The nonzero minimum differences show no frozen adjacent pair in any tested region.

| Region | Mean absolute grey difference | Minimum adjacent difference | Mean optical flow (pixels/frame) |
|---|---:|---:|---:|
| sky | 0.2028 | 0.1925 | 0.0349 |
| lake | 4.0012 | 3.6960 | 0.7073 |
| grass | 1.8509 | 1.5478 | 0.2333 |
| tree | 6.4037 | 5.2957 | 0.2983 |

Per-second mean absolute grey differences (seconds 1–10):

- sky: 0.207, 0.208, 0.204, 0.201, 0.201, 0.202, 0.203, 0.201, 0.200, 0.200
- lake: 4.017, 3.953, 4.021, 4.047, 4.072, 3.954, 4.005, 3.960, 3.965, 4.019
- grass: 1.917, 1.739, 1.931, 1.908, 1.901, 1.682, 1.878, 1.967, 1.870, 1.708
- tree: 6.557, 5.907, 6.156, 6.751, 6.260, 5.774, 7.185, 6.860, 6.576, 5.993

Evidence: `out/checks/contact_sheet.jpg`, `early_motion_sheet.jpg`, `metrics.json`, `scene_audit.json`, `final_verification.json`, and `video_metadata.json`. Initial and revised preview images are retained in the checks directory.
