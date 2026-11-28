# Task: a rescue helicopter lifting off a helipad at golden hour, rotor downwash kicking up dust and grass

Make a 10 s photorealistic cinematic shot (slow low-angle dolly) of a detailed red-and-white rescue helicopter lifting off a concrete helipad in a grassy field at golden hour:
- Real 3D simulation (Blender particle / Mantaflow smoke-dust simulation or physics - hand-keyed fake effects alone are NOT accepted): rotor downwash blows a ring of dust and loose grass/leaves outward from the pad, grass bends in the wind field, the dust cloud drifts and thins, across all 240 frames; the helicopter spools up, lightens on its skids and climbs out of frame naturally.
- Hard-surface detail in Cycles OPTIX GPU: fuselage panels, rivets, windows with interior, skids, tail rotor, decals, slight wear; main and tail rotors spinning with correct motion blur (no stroboscopic frozen blades).
- Cinematography: warm low sun, long shadows, atmospheric haze, shallow depth of field on the grass foreground.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
