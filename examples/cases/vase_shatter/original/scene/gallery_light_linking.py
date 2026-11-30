import bpy, os, sys, json
import numpy as np
ROOT=os.path.dirname(os.path.abspath(__file__))
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m2'
scene=bpy.context.scene
scene.frame_set(1)
receivers=bpy.data.collections['GalleryReceivers']
lights=[o for o in scene.objects if o.name.startswith('Gallery light |')]
shards=[o for o in scene.objects if o.name.startswith('Porcelain shard')]
assert all(o.name not in receivers.objects for o in shards)
assert all(o.light_linking.receiver_collection==receivers for o in lights)
assert all(o.name not in receivers.objects for o in [bpy.data.objects['Walnut museum pedestal'],bpy.data.objects['Polished limestone floor | collision slab']])
for obj in scene.objects:
    if obj.type=='MESH':obj.pass_index=1 if obj in shards else 0
layer=scene.view_layers[0]
layer.use_pass_diffuse_direct=True;layer.use_pass_glossy_direct=True;layer.use_pass_transmission_direct=True;layer.use_pass_object_index=True
layer.update_render_passes()
scene.cycles.use_adaptive_sampling=False
scene.cycles.use_denoising=False
layer.cycles.use_denoising=False
pref=bpy.context.preferences.addons['cycles'].preferences;pref.compute_device_type='OPTIX';pref.get_devices()
for device in pref.devices:device.use=device.type=='OPTIX'
scene.cycles.device='GPU';scene.render.threads_mode='FIXED';scene.render.threads=6
scene.use_nodes=True;tree=scene.node_tree;tree.nodes.clear()
rl=tree.nodes.new('CompositorNodeRLayers')
add=tree.nodes.new('CompositorNodeMixRGB');add.blend_type='ADD';add.inputs[0].default_value=1
add2=tree.nodes.new('CompositorNodeMixRGB');add2.blend_type='ADD';add2.inputs[0].default_value=1
tree.links.new(rl.outputs['DiffDir'],add.inputs[1]);tree.links.new(rl.outputs['GlossDir'],add.inputs[2]);tree.links.new(add.outputs[0],add2.inputs[1]);tree.links.new(rl.outputs['TransDir'],add2.inputs[2])
output=tree.nodes.new('CompositorNodeOutputFile');output.base_path=TMP;output.format.file_format='OPEN_EXR';output.format.color_depth='32';output.format.color_mode='RGBA'
output.file_slots[0].path='direct_';tree.links.new(add2.outputs[0],output.inputs[0])
mask=tree.nodes.new('CompositorNodeIDMask');mask.index=1;tree.links.new(rl.outputs['IndexOB'],mask.inputs[0])
mask_out=tree.nodes.new('CompositorNodeOutputFile');mask_out.base_path=TMP;mask_out.format.file_format='OPEN_EXR';mask_out.format.color_depth='32';mask_out.file_slots[0].path='mask_';tree.links.new(mask.outputs[0],mask_out.inputs[0])
composite=tree.nodes.new('CompositorNodeComposite');tree.links.new(rl.outputs['Image'],composite.inputs[0])
folder=ROOT+'/out/preview/gallery_light_linking';os.makedirs(folder,exist_ok=True)
data={}
for label,enabled in [('on',True),('off',False)]:
    for obj in lights:obj.hide_render=not enabled
    output.file_slots[0].path=label+'_direct_';mask_out.file_slots[0].path=label+'_mask_'
    scene.render.filepath=folder+'/'+label+'.png'
    bpy.ops.render.render(write_still=True)
    image=bpy.data.images.load(TMP+'/'+label+'_direct_0001.exr',check_existing=False)
    values=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(values);data[label]=values.reshape(720,1280,4)
    bpy.data.images.remove(image)
image=bpy.data.images.load(TMP+'/on_mask_0001.exr',check_existing=False)
values=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(values);hero=values.reshape(720,1280,4)[:,:,0]>.99
# Ignore boundary pixels where motion blur mixes object IDs.
hero[1:-1,1:-1]&=hero[:-2,1:-1]&hero[2:,1:-1]&hero[1:-1,:-2]&hero[1:-1,2:]
on=data['on'][hero,:3];off=data['off'][hero,:3];difference=np.abs(on-off)
for obj in scene.objects:
    if obj.type=='LIGHT':obj.hide_render=not obj.name.startswith('Gallery light |')
for node in scene.world.node_tree.nodes:
    if node.type=='BACKGROUND':node.inputs['Strength'].default_value=0
output.file_slots[0].path='isolated_direct_';mask_out.file_slots[0].path='isolated_mask_'
scene.render.filepath=folder+'/isolated_new_lights.png'
bpy.ops.render.render(write_still=True)
image=bpy.data.images.load(TMP+'/isolated_direct_0001.exr',check_existing=False)
values=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(values);isolated=values.reshape(720,1280,4)[:,:,:3]
hero_isolated=isolated[hero]
report={'lights':[{'name':o.name,'receiver_collection':o.light_linking.receiver_collection.name,'watts':o.data.energy,'color':list(o.data.color)} for o in lights],'receivers':[o.name for o in receivers.objects],'hero_excluded':True,'pedestal_and_floor_excluded':True,'hero_pixels':int(hero.sum()),'isolated_new_lights_hero_direct_max_linear':float(hero_isolated.max()),'isolated_new_lights_hero_direct_mean_linear':float(hero_isolated.mean()),'isolated_new_lights_architecture_direct_mean_linear':float(isolated[~hero].mean()),'hero_on_off_signed_mean_relative_difference':float((on-off).mean()/off.mean()),'hero_direct_pass_mean_absolute_difference_linear':float(difference.mean()),'hero_direct_pass_mean_relative_difference':float(difference.mean()/np.maximum(off.mean(),1e-8)),'hero_direct_pass_p99_difference_linear':float(np.quantile(difference,.99)),'sampling':'48 fixed samples without denoising; sums diffuse, glossy and transmission direct passes'}
json.dump(report,open(ROOT+'/out/gallery_light_linking.json','w'),indent=2)
print('LIGHT LINKING',report['hero_direct_pass_mean_relative_difference'],report['hero_pixels'],flush=True)
