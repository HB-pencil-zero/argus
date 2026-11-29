import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
fog=bpy.data.objects['Depth stratified twilight mist'];fog.dimensions=(150,180,30);fog.location=(0,60,12)
m=bpy.data.materials['Smooth blue atmospheric volume'];m.cycles.volume_step_rate=16;m.cycles.volume_sampling='DISTANCE'
f=bpy.data.materials['Baked combustion render shader'];f.cycles.volume_sampling='DISTANCE';f.cycles.volume_step_rate=1.5
s.cycles.volume_step_rate=2;s.cycles.volume_max_steps=256
s.cycles.adaptive_threshold=.065;s.cycles.adaptive_min_samples=16
s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.render.filepath=str(OUT/'preview/optimized.png');bpy.ops.render.render(write_still=True)
