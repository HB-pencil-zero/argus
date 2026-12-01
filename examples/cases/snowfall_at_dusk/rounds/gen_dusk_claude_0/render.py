# final render: blender -b out/scene.blend -P render.py -- START END   (writes out/frames/####.png, skips existing)
import bpy, sys, os
a = sys.argv[sys.argv.index('--') + 1:]; s0, s1 = int(a[0]), int(a[1])
sc = bpy.context.scene
pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'OPTIX'; pr.get_devices()
for d in pr.devices: d.use = (d.type == 'OPTIX')
sc.cycles.device = 'GPU'
sc.cycles.samples = int(os.environ.get('SPP', 64)); sc.cycles.adaptive_threshold = 0.03
out = '__ROUND_DIR__/out/frames/'
os.makedirs(out, exist_ok=True)
for f in range(s0, s1 + 1):
    p = f'{out}{f:04d}.png'
    if os.path.exists(p): continue
    sc.frame_set(f); sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
