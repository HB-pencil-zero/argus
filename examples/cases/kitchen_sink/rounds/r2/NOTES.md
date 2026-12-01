# Kitchen sink: simulated fill and drain

## Delivery

444 frames at 1280 × 720, 24 fps (18.5 seconds). `make_scene.py` builds the entire scene, runs a low-resolution preview, bakes the final liquid, runs two Cycles GPU render workers, measures the liquid, encodes H.264, and validates the output. The supplied HDR is packed into the Blender file. Simulation caches are kept under `$TMPDIR/cache_final`; preserve that directory to re-render the simulation in the saved `.blend`.

Fresh pipeline: `${ARGUS_PYTHON} make_scene.py all`. The `final`, `encode`, and `audit` stages are also available. Render workers skip completed numbered PNGs and write each new frame to a temporary PNG before renaming it.

## Cards and checks

### leak-proof-flip-setup-for-a-basin

A hidden-from-rays solid block has a rounded basin cavity and cylindrical drain bore cut from it with applied booleans. It is separate from the visible steel. Collision objects remain enabled for simulation evaluation. The visible prep sink is 85 mm deep. Its lower cavity and floor exactly match the collision basin; the conservative collision proxy continues above the visible lip, outside the observed water surface. The final tight domain is 0.54 × 0.43 × 0.485 m at resolution 160 (reduced from the suggested 176 after timing and flow calibration), with mesh scale 2, smoothing 2/2, reconstruction particle radius 1.6, and FLIP ratio 0.97. Eight fixed substeps are enforced by enabling adaptive stepping while setting both limits to 8.

The calibrated inlet is a 7.5 mm radius, 6 mm high cylinder inside the aerator. Surface distance is zero; initial velocity is 1 m/s downward with a small horizontal component. The tap runs on frames 13–227. Simulation time scale is 0.8 during filling and rises after the tap closes to 1.25 for draining. A 51.6 mm diameter, 16 mm thick collision stopper rises 22 mm on frames 248–264, opening a 48 mm bore with an outflow cylinder below it. The stopper has one collision subframe.

The completed resolution-80 calibration bake took 630.53 seconds. Its measured volume rose from 0.153 L at 1 s to 4.871 L at 10 s, then fell to 0.816 L at 18.5 s. All sampled low-resolution leak checks returned zero. Final measurements rise every sampled second while filling, plateau near 5.1 L after shutoff, and fall after the stopper opens. Peak volume is 5.1321 L; final volume is 0.4506 L (8.8% of peak). Every sampled final leak check returned zero. Native Blender cache verification also passed: frame 216 has 123,906 vertices and 4.88003 L, matching the independently read surface cache.

### materials-and-light-for-a-kitchen-sink

Water uses Principled transmission 1, IOR 1.333, roughness 0.015, smooth normals, and weak blue absorption. Steel uses metalness 1, roughness 0.22, anisotropy 0.6, and directional noise bump. Chrome roughness is 0.055. The charcoal quartz has thresholded fine speckles and roughness 0.35; the wall has individual glazed subway tiles with grout. Lighting combines the supplied blinds HDR, a warm 1.2 × 0.8 m window area light, and a cool fill. The card's brighter lighting was tested and reduced to 65 W plus 25 W for highlight control at this scene scale. Final rendering uses Cycles GPU, 128 samples, adaptive sampling, denoising, transmission and transparent bounces 16, glossy bounces 8, AgX Medium High Contrast.

The preview full-basin still shows a clear, reflective liquid surface and refracted steel/drain underneath; chrome has bright reflections and the countertop speckles are readable. I inspected final frames 192, 248, 280, and 444, the contact sheet, and the independently rendered saved scene at frame 216. The clear surface, bent drain reflection, chrome highlights, and quartz speckles are visible. The bright steel bottom remains visible through the liquid.

### render-while-baking

The bake and two GPU workers run in separate Blender processes on the assigned CUDA device. Workers render alternating frames after the matching Mantaflow surface cache and a later cache frame exist. They read the actual BOBJ surface vertices and faces, convert the cache coordinate system, and shade that simulated geometry. No water shape keys, procedural animated surface, or hand-animated water geometry is used. This also avoids relying on a whole-bake completion flag while the bake is still in progress.

The 80-resolution, 32-sample preview established timing and exposed stability issues. Final PNGs appeared while the final bake was active. The final bake took 79.89 minutes. The first final PNG was written before the bake completed; the last PNG finished 8.6 seconds after it. All 444 frames and the encoded video finished about 126.2 minutes after task start, inside the 150-minute budget. Each PNG was opened and verified at 1280 × 720. ffprobe confirms H.264, yuv420p, 24/1 fps, exactly 444 decoded frames, and 18.500000 seconds. Encoding used ffmpeg/libx264, CRF 18, slow preset, and faststart.

### tell-the-water-story-with-the-camera

The 18.5-second film starts empty; the tap opens at 0.5 s, runs until 9.5 s, and the camera cuts at frame 244 to a higher view of the basin and stopper. The stopper lifts at about 10.3–11 s and water drains for the remainder. Both cameras move slowly; the filling camera orbits about ten degrees. Camera framing is checked against the rim and faucet height at both ends of each shot. The sink dominates the image; the soap dispenser is secondary. The low-resolution contact frames show the stream, impact ripples, rising level, and exposed drain. The final contact sheet shows the connected stream and impact zone during filling, the retained surface before the cut, the lifted stopper, and the falling level in the overhead view. The surface stays below the visible lip. The actual peak depth is below the exact two-thirds target; the final visible basin is a shallow prep sink, and its water level is still clearly readable.

### what-good-sink-water-looks-like

All liquid geometry is generated by Mantaflow FLIP. The visible falling stream and splash are part of the same simulation as the retained water. The off-center stream introduces circulation; no drawn swirl is added. A trial vortex force field caused unstable results even during its zero-strength interval and was removed. The final scene uses the physical inlet, gravity, collisions, moving stopper, and bore outflow. Separate secondary foam/spray particle rendering was omitted; the surface reconstruction itself supplies the impact turbulence and liquid droplets.

The full-basin and mid-drain frames show actual simulated surface motion and refraction. The measured trend and `out/volume_curve.png` show rising, a short plateau, and draining. Drain motion is asymmetric and gently circulatory, but it does not form a pronounced visible funnel. This is a visual shortfall against the card’s vortex target.

## Final measured liquid volume

| Time (s) | Frame | Liquid (L) |
|---:|---:|---:|
| 0.042 | 1 | 0.0000 |
| 1 | 24 | 0.1982 |
| 2 | 48 | 1.5123 |
| 3 | 72 | 2.4040 |
| 4 | 96 | 2.8855 |
| 5 | 120 | 3.3443 |
| 6 | 144 | 3.7517 |
| 7 | 168 | 4.1488 |
| 8 | 192 | 4.5238 |
| 9 | 216 | 4.8800 |
| 10 | 240 | 5.1059 |
| 11 | 264 | 4.6050 |
| 12 | 288 | 2.9218 |
| 13 | 312 | 1.8314 |
| 14 | 336 | 1.2016 |
| 15 | 360 | 0.8870 |
| 16 | 384 | 0.7121 |
| 17 | 408 | 0.5841 |
| 18 | 432 | 0.4838 |
| 18.5 | 444 | 0.4506 |

Additional plateau samples: frame 228 / 9.5 s = 5.0457 L; frame 236 / 9.833 s = 5.0902 L; frame 248 / 10.333 s = 5.1321 L. The small post-shutoff change is less than 2%, including the last falling stream and surface reconstruction changes. Full results are in `out/volumes.json`. These are volumes of the reconstructed liquid surface, including the stream, rather than an independent particle-mass measurement. Leakage is checked for mesh vertices below z = 0.01 m outside a 0.037 m radius around the drain bore.

## Remaining limitations

The drain swirl is modest, with no dramatic whirlpool. The basin does not reach the exact two-thirds-depth target. The final frame retains about 0.45 L as a shallow film/puddle, so it is nearly empty rather than completely dry; a few small mesh-scale scallops remain at the waterline. Separate whitewater particles were not rendered, and the movie is silent.

The collision proxy extends above the visible rim as a conservative guard. Its floor and cavity below the lip match the visible basin, and the observed pooled surface remains below the lip; no water mesh was moved, reshaped, or animated to obtain the shallower framing.


## Review artifacts

- `out/contact_sheet.jpg`: six final frames.
- `out/volume_curve.png` and `out/volumes.json`: reconstructed liquid volumes.
- `out/validation.json`: image/video format checks.
- `out/scene_check.png` and `out/scene_check.json`: successful native-cache render from the saved Blender scene.
- `out/timing.json`: concurrency and elapsed-time evidence.
