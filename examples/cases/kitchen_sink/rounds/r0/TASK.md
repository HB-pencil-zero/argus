NOTE: your previous session in this folder was cut off by a network error (rate limit) while you were working. Continue from what is here (make_scene.py, out/): finish the task - all frames, the video and NOTES.md; fix anything you were still unhappy with.

# Task: water fills a kitchen sink, then drains

Make a short video of a kitchen sink: water runs from the tap and fills the basin, then the plug is pulled and it drains.

The water must be a real fluid simulation (for example Blender's Mantaflow liquid). Hand-animated meshes, shape keys
or animated textures are not accepted.

Assets (read only): `${ARGUS_ASSETS}/sink/blinds_4k.hdr` (an
environment light you may use). Everything else you build.

Output in this folder: `make_scene.py` (the whole pipeline), `out/scene.blend`, `out/frames/0001.png ...`
(1280 x 720, 24 fps, 15-20 s) and `out/video.mp4` (ffmpeg, libx264, yuv420p).

Rules: work only inside this folder (and read the assets named above); do not look at any other folder on this
machine. Blender: `${ARGUS_BLENDER}` (headless, `-b -P script.py`); Python:
`${ARGUS_PYTHON}`. GPU: the one in CUDA_VISIBLE_DEVICES (shared with other jobs). Temporary files and caches go
to $TMPDIR (the root disk is full). You have about 150 minutes in total, including rendering: plan so all frames
finish. Look at your own frames to judge your work. At the end write NOTES.md: what you did, how you checked it,
what is still wrong.
