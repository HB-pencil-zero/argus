# Task: sunset over a lake on a windy evening

Make a 10 s video (fixed camera) of a sunset over a wide lake on a windy evening: the sun low over the far shore,
clouds drifting across the sky, the water surface and the grass in the foreground moving in the wind. Clouds must be
real 3D volumes and the motion of water and grass must come from the wind, not from a moving image.

Assets (read only): `__ARGUS_ASSETS__/sky/` - Poly Haven models (grass,
trees, rocks, ...), textures and HDRIs (models/<name>/ hold .blend or .gltf files with textures). Use whatever you need.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png`
(1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets named above); do not look at any other folder on this
machine. Blender: `__ARGUS_BLENDER__` (headless, `-b -P script.py`), Cycles on the GPU in
CUDA_VISIBLE_DEVICES (shared with other jobs). Python: `__ARGUS_PYTHON__` (numpy, opencv). Temporary files and
caches go to $TMPDIR (the root disk is full). You have about 150 minutes in total, including rendering: plan so all
frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked
it, what is still wrong.
