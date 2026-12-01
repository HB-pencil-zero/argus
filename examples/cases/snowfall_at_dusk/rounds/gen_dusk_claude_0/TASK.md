# Task: snow falling at dusk in a fir forest

Make a 10 s video of snow falling at dusk in a fir forest, by an old street lamp with a bench, with the camera slowly
pushing in. The snow must be a real physical simulation: flakes are 3D particles that fall under gravity and wind,
and snow lying on the ground and objects is built up from where they land. A hand-made coverage curve, an animated
texture or an image overlay is not accepted.

Assets (read only): `__ARGUS_ASSETS__/sky/` - Poly Haven models (fir trees,
a street lamp, a bench, rocks, stumps, ...), textures (snow, ...) and HDRIs (winter evening, snowy forest, ...).

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png`
(1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets named above); do not look at any other folder on this
machine. Blender: `__ARGUS_BLENDER__` (headless, `-b -P script.py`), Cycles on the GPU in
CUDA_VISIBLE_DEVICES (shared with other jobs). Python: `__ARGUS_PYTHON__` (numpy, opencv). Temporary files and
caches go to $TMPDIR (the root disk is full). You have about 150 minutes in total, including rendering: plan so all
frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked
it, what is still wrong.
