# Task: cola pouring over clear ice into a tall highball glass (macro beverage commercial)

Make a 10 s photorealistic macro beverage commercial (slow cinematic push-in) of dark cola pouring from a glass bottle over large clear ice cubes in a tall highball glass on a dark stone bar top:
- Real 3D fluid simulation (Blender Mantaflow Liquid — hand-animated meshes, shape keys or animated textures are NOT accepted): the cola stream hits the ice, splashes, fills the glass and rises, with carbonation: rising bubble streams and a light tan foam head that forms and then partly settles, across all 240 frames.
- Optics in Cycles OPTIX GPU: thin glass (IOR ~1.5) with crisp softbox highlights; cola as a translucent dark-amber liquid (volume absorption, warm backlight card behind the glass so the liquid glows amber at the edges — NEVER dead black); clear ice with internal refraction; condensation droplets on the glass; high transmission/glossy bounce limits.
- Cinematography: dark moody bar, warm rim light, creamy shallow depth of field, a slice of lime on the rim is optional.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an environment light you may use). Everything else you build procedurally at high precision.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ... 0240.png` (1280 x 720, 24 fps, 10 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets file named above); do not look at any other folder on this machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`), Cycles on the GPU in CUDA_VISIBLE_DEVICES. Python: `${ARGUS_PYTHON}` (numpy, opencv). Temporary files and caches go to $TMPDIR (fast local RAM disk — NEVER put fluid caches in this folder). You have about 150 minutes in total, including rendering: plan so all frames finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it, what is still wrong.
