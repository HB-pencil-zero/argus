import bpy, sys, os
ROOT=os.path.dirname(os.path.abspath(__file__))
sc=bpy.context.scene
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for device in pref.devices:device.use=device.type=='OPTIX'
sc.cycles.device='GPU';sc.render.threads_mode='FIXED';sc.render.threads=6
folder=ROOT+'/out/preview/quality';os.makedirs(folder,exist_ok=True)
for frame in [87,88,89,239]:
 sc.frame_set(frame);sc.render.filepath=folder+'/%04d.png'%frame;bpy.ops.render.render(write_still=True)
# Temporary crop settings are deliberately confined to this unsaved diagnostic process.
sc.frame_set(240);sc.cycles.samples=256;sc.cycles.use_denoising=False;sc.cycles.use_adaptive_sampling=False;sc.use_nodes=False
sc.render.use_border=True;sc.render.use_crop_to_border=True
sc.render.border_min_x=.15;sc.render.border_max_x=.70;sc.render.border_min_y=.05;sc.render.border_max_y=.48
sc.render.filepath=folder+'/undenoised_floor_crop.png';bpy.ops.render.render(write_still=True)
