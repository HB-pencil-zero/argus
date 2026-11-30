import bpy, sys, os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gallery_audit import architecture
scene=bpy.context.scene
args=sys.argv[sys.argv.index('--')+1:]
folder,mode,frames=args[:3]
if mode=='neutral':
    material=bpy.data.materials.new('Diagnostic neutral roughness 0.45');material.use_nodes=True
    p=material.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.35,.35,.35,1);p.inputs['Roughness'].default_value=.45
    for obj in scene.objects:
        if architecture(obj) and obj.type=='MESH':obj.data.materials.clear();obj.data.materials.append(material)
    scene.camera.data.dof.use_dof=False
if mode=='lights_off':
    for obj in scene.objects:
        if obj.name.startswith('Gallery light |'):obj.hide_render=True
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for device in pref.devices:device.use=device.type=='OPTIX'
scene.cycles.device='GPU';scene.render.threads_mode='FIXED';scene.render.threads=6
for frame in map(int,frames.split(',')):
    scene.frame_set(frame);scene.render.filepath=os.path.abspath(folder+'/%04d.png'%frame);bpy.ops.render.render(write_still=True)
