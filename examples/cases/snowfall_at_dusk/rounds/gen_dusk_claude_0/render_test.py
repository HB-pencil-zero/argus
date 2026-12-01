# quick test render of a few frames from a saved blend: blender -b file.blend -P render_test.py -- frames samples outprefix
import bpy, sys
a = sys.argv[sys.argv.index('--') + 1:]
frames = [int(x) for x in a[0].split(',')]; spp = int(a[1]); pre = a[2]
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'GPU'
pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'OPTIX'; pr.get_devices()
for d in pr.devices: d.use = (d.type == 'OPTIX')
sc.cycles.samples = spp
if len(a) > 3: sc.render.resolution_percentage = int(a[3])
for f in frames:
    sc.frame_set(f); sc.render.filepath = f'{pre}{f:04d}.png'; bpy.ops.render.render(write_still=True)
