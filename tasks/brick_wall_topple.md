# Task: a freestanding brick wall toppling and collapsing (rigid-body destruction, construction site)

Make a 10 s photorealistic shot of a freestanding red brick wall section toppling over and breaking apart as it hits the ground:
- Real 3D simulation (Blender rigid-body physics on individual bricks or fractured chunks - hand-animated pieces are NOT accepted): the wall tilts past its balance point, accelerates as it falls, hits the ground with a heavy impact, and breaks into tumbling bricks and fragments that bounce, roll and settle with plausible friction and weight; dust puffs on impact; across all 240 frames (the wall must visibly accelerate during the fall).
- Materials in Cycles OPTIX GPU: weathered red clay bricks with mortar joints (fracture faces may expose raw brick or broken mortar), concrete or packed dirt ground with surface detail.
- Cinematography: outdoor construction site or demolition yard lighting (overcast day or golden hour), handheld or tracking camera following the collapse, shallow depth of field.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
