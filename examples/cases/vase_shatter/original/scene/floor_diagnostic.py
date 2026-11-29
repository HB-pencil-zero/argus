import bpy, os, sys
ROOT=os.path.dirname(os.path.abspath(__file__))
mode=sys.argv[sys.argv.index('--')+1]
floor=bpy.data.objects['Polished limestone floor | collision slab']
original=floor.data.materials[0]
if mode=='neutral':
 material=bpy.data.materials.new('TEMP diagnostic neutral polished floor');material.use_nodes=True
 p=material.node_tree.nodes.get('Principled BSDF')
 p.inputs['Base Color'].default_value=(.12,.12,.12,1);p.inputs['Metallic'].default_value=0;p.inputs['Roughness'].default_value=.10;p.inputs['IOR'].default_value=1.5
 floor.data.materials[0]=material
elif mode=='no_bump':
 material=original.copy();floor.data.materials[0]=material
 p=material.node_tree.nodes.get('Principled BSDF')
 for link in list(p.inputs['Normal'].links):material.node_tree.links.remove(link)
sc=bpy.context.scene
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for device in pref.devices:device.use=device.type=='OPTIX'
sc.cycles.device='GPU';sc.render.threads_mode='FIXED';sc.render.threads=6
folder=ROOT+'/out/preview/diagnostic/'+mode;os.makedirs(folder,exist_ok=True)
for frame in [1,88,240]:
 sc.frame_set(frame);sc.render.filepath=folder+'/%04d.png'%frame;bpy.ops.render.render(write_still=True)
floor.data.materials[0]=original
