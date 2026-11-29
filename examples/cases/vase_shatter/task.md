# Task: a porcelain vase falling and shattering on a stone floor (slow-motion product destruction)

Make a 10 s photorealistic slow-motion shot of a blue-and-white porcelain vase toppling off a wooden pedestal and shattering on a polished stone floor:
- Real 3D simulation (Blender rigid-body physics on a fractured mesh, e.g. Cell Fracture / Voronoi shards - hand-animated pieces are NOT accepted): the vase tips, falls, hits the floor and breaks into many shards of varied size that bounce, slide and come to rest with plausible friction; small chips and dust puffs; across all 240 frames (slow motion around the impact).
- Materials in Cycles OPTIX GPU: glazed porcelain with a painted blue pattern outside and unglazed white ceramic on the fracture faces (inner faces must read as broken ceramic), glossy stone floor with reflections.
- Cinematography: museum or elegant hall lighting, soft key + rim, shallow depth of field, camera low near the floor.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
