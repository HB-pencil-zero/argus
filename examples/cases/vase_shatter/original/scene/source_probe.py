import bpy,os,sys
from mathutils import Vector
sc=bpy.context.scene
for f in range(1,85):sc.frame_set(f);bpy.context.view_layer.update()
sc.camera.animation_data_clear();sc.camera.location=(1.4,-3.1,.55)
sc.camera.rotation_euler=(Vector((.23,.07,.15))-sc.camera.location).to_track_quat('-Z','Y').to_euler()
focus=bpy.data.objects['Focus | moving porcelain plane'];focus.animation_data_clear();focus.location=(.23,.07,.15)
sc.view_settings.exposure=-.35
sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.014
for name,power in [('Large warm museum softbox',760),('Cool long window rim',1080),('Front porcelain silk',65)]:bpy.data.lights[name].energy=power
bpy.data.lights['Large warm museum softbox'].specular_factor=.6;bpy.data.lights['Cool long window rim'].specular_factor=.4
bpy.data.materials['Gallery air | subtle aerial depth'].node_tree.nodes.get('Principled Volume').inputs['Density'].default_value=.0025
sc.render.use_motion_blur=False;sc.cycles.samples=64
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for d in pref.devices:d.use=d.type=='OPTIX'
folder='out/preview/probe';os.makedirs(folder,exist_ok=True);sc.render.filepath=folder+'/0084.png'
bpy.ops.render.render(write_still=True)
