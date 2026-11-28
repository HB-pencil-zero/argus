# Task: red silk cloth sliding off a bronze sculpture in an unveiling (cloth simulation)

Make a 10 s photorealistic unveiling shot: a large red silk cloth draped over a bronze sculpture on a plinth is pulled away and slides off, revealing the sculpture:
- Real 3D simulation (Blender cloth simulation with collision and self-collision - shape keys or hand-sculpted frames are NOT accepted): the silk clings to the form of the sculpture, folds and ripples as it is pulled by a pinned corner, slides off with flowing secondary motion and settles on the floor, across all 240 frames, without passing through the sculpture.
- Materials in Cycles OPTIX GPU: silk with sheen/anisotropic highlights and thin translucency, a detailed bronze sculpture (detailed model) with patina, marble plinth.
- Cinematography: gallery opening, spotlight on the sculpture, dark background, slow push-in.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
