import bpy, os,sys
scene=bpy.context.scene
args=sys.argv[sys.argv.index('--')+1:]
folder=args[0]
scene.camera.data.dof.use_dof=args[1]!='off'
if args[1] not in ['on','off']:scene.camera.data.dof.aperture_fstop=float(args[1])
pref=bpy.context.preferences.addons['cycles'].preferences
pref.compute_device_type='OPTIX';pref.get_devices()
for device in pref.devices:device.use=device.type=='OPTIX'
scene.cycles.device='GPU';scene.render.threads_mode='FIXED';scene.render.threads=6
for frame in map(int,args[2].split(',')):
    scene.frame_set(frame)
    scene.render.filepath=os.path.abspath(folder+'/%04d.png'%frame)
    bpy.ops.render.render(write_still=True)
