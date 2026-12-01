import bpy, sys, os, time
sys.argv = ["x", "--", "none"]
exec(open("__ROUND_DIR__/make_scene.py").read())
sc = bpy.context.scene
pr = bpy.context.preferences.addons["cycles"].preferences
pr.compute_device_type = "OPTIX"; pr.get_devices()
for d in pr.devices: d.use = d.type == "OPTIX"
sc.cycles.samples = int(os.environ.get("SPP", "32"))
sc.render.resolution_percentage = int(os.environ.get("PCT", "50"))
os.makedirs(OUT + "/test", exist_ok=True)
for f in [int(x) for x in os.environ.get("FR", "1,120,240").split(",")]:
    t0 = time.time(); sc.frame_set(f); apply_frame(f)
    sc.render.filepath = OUT + "/test/t_%04d.png" % f
    bpy.ops.render.render(write_still=True); print("[snow] test frame", f, time.time() - t0, flush=True)
