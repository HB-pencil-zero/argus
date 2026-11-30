# Task: a long domino chain reaction spiralling across a wooden table (rigid-body physics)

Make a 10 s photorealistic macro shot of a long chain of dominoes (at least 300 pieces) laid in a spiral and branching pattern on a wooden table toppling in a chain reaction:
- Real 3D simulation (Blender rigid-body physics - keyframed rotations are NOT accepted): each domino is pushed by the previous one, the wave travels at a physically plausible speed, branches split, the final pieces knock over a small trigger (e.g. a marble rolling into a cup), across all 240 frames.
- Materials in Cycles OPTIX GPU: glossy lacquered dominoes with engraved white pips, wood table with real grain texture, a few props (books, a lamp) in the background.
- Cinematography: tracking camera that follows the wave front at a low angle, shallow depth of field, warm interior light.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
