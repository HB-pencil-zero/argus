# Task: crackling campfire in a pine forest clearing at twilight

Make a 10 s photorealistic video (slow cinematic push-in camera) of a stone-ringed campfire burning in a pine forest clearing at twilight:
- A ring of natural mossy stones and charred logs on a forest floor with scattered pine needles, grass tufts, tree stumps, and surrounding fir/pine trees fading into misty twilight depth.
- Real 3D volumetric fire and rising smoke (Blender Mantaflow Gas/Fire+Smoke simulation — not a flat animated card or faked emissive blob) dancing naturally upward with wind drift, plus glowing floating ember sparks drifting up into the cool blue twilight air.
- Warm flickering firelight illuminating the surrounding stones, grass, tree trunks, and drifting smoke from below, creating strong cinematic warm-vs-cool contrast against the deep blue twilight forest and subtle volumetric ground mist.

Assets (read only): `${ARGUS_ASSETS}/sky/` - Poly Haven models (fir trees, pine trees, rocks, tree stumps, grass clumps, ...), textures (brown_mud_leaves_01, leafy_grass, ...) and HDRIs (winter_evening_2k, snowy_forest_2k, ...). Use whatever you need.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets folder named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put simulation caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
