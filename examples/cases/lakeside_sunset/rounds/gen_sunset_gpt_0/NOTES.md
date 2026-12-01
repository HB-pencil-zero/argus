# Wind on the Lake

Completed the fixed-camera, 10-second sunset scene. Deliverables are `make_scene.py`, `out/scene.blend`, `out/frames/0001.png` through `0240.png`, and `out/video.mp4`. All frames are 1280 × 720. The MP4 is 24 fps, encoded with ffmpeg/libx264, CRF 18, yuv420p, and fast-start metadata. It has no audio.

## Scene and motion

The scene includes a low sun, a warm-to-blue procedural evening sky, distant wooded hills, a broad lake, shoreline rocks, grasses, reeds, and atmospheric haze. The rocks use the supplied Poly Haven `rock_moss_set_01` asset; its three texture images are packed into the Blender file. Other scenery is constructed procedurally.

Clouds are 46 actual participating 3D volumes, with turbulent internal density and soft spatial envelopes. They scatter and shadow light in Cycles. Cloud groups drift with the shared wind control; they are not image planes or a moving sky photograph.

The lake has 162,811 mesh vertices and eight wind-aligned gravity-wave components, using the deep-water dispersion relationship. Smaller capillary detail comes from wind-advected procedural surface normals. Grass and reed geometry bends under a spatial gust field, with bending weights fixed to zero at the roots. Water displacement, grass bending, capillary travel, and cloud advection reference the common wind strength. The camera has no animation.

Rendered with Blender 4.5.10 Cycles on the assigned GPU through OptiX, with 64 maximum samples, adaptive sampling, and denoising. Temporary files and caches are directed to `.tmp` within this workspace.

## Checks

- Inspected full-resolution beginning, middle, and ending frames, the six-frame `out/contact_sheet.jpg`, and a frame decoded from the MP4.
- Decoded all 240 PNGs, checked their names and dimensions, and confirmed 240 distinct pixel hashes.
- ffprobe confirmed H.264, yuv420p, 1280 × 720, 24/1 fps, 240 frames, and exactly 10.000000 seconds. A full ffmpeg decode passed.
- Scene checks confirmed a fixed camera, stationary grass roots, moving water vertices and grass tips, and cloud travel of approximately (20.59, 7.45, 0) meters over the frame range.
- Setting the shared wind strength to zero stopped water geometry, grass geometry, and cloud motion. There are no animated image textures.
- Reopened the saved scene and confirmed all three file textures are packed, with no unpacked file images. The visible sun does not cast a spurious shadow over its matching directional light.

Machine-readable results are in `out/scene_checks.json` and `out/validation.json`.

## Reproduction

Run the complete build, render, encode, and validation pipeline:

```bash
__ARGUS_PYTHON__ make_scene.py
```

Existing PNGs are skipped for resumability. Remove the generated frame PNGs before rerendering a changed scene. Independent checks:

```bash
__ARGUS_PYTHON__ make_scene.py --check
__ARGUS_PYTHON__ make_scene.py --validate
```

## Remaining limitations

Wind response is an analytic geometric model, not a full fluid or cloth simulation. Waves do not physically break against the rocks, and grass blades have no collision solver. Cloud density shapes drift without weather evolution. Distant hills and trees are simplified, and denoising softens some fine cloud and water detail. The clip is not designed as a seamless loop.
