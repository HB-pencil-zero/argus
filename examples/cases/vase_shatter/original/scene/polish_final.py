import bpy,os
sc=bpy.context.scene
# Glossy rays see a controlled cool environment; the supplied HDR still illuminates diffuse paths.
nt=sc.world.node_tree;lp=next(n for n in nt.nodes if n.type=='LIGHT_PATH');mix=next(n for n in nt.nodes if n.type=='MIX_SHADER');add=nt.nodes.new('ShaderNodeMath');add.operation='MAXIMUM';nt.links.new(lp.outputs['Is Camera Ray'],add.inputs[0]);nt.links.new(lp.outputs['Is Glossy Ray'],add.inputs[1]);nt.links.new(add.outputs[0],mix.inputs[0])
sc.cycles.sample_clamp_indirect=3;sc.cycles.sample_clamp_direct=12;sc.cycles.blur_glossy=1;sc.cycles.caustics_reflective=False;sc.cycles.caustics_refractive=False
sc.cycles.use_denoising=True
sc.view_layers[0].cycles.use_denoising=True
sc.view_layers[0].cycles.denoising_store_passes=True
sc.use_nodes=True;nt=sc.node_tree;nt.nodes.clear();rl=nt.nodes.new('CompositorNodeRLayers');dn=nt.nodes.new('CompositorNodeDenoise');dn.prefilter='ACCURATE';nt.links.new(rl.outputs['Image'],dn.inputs['Image']);nt.links.new(rl.outputs['Denoising Normal'],dn.inputs['Normal']);nt.links.new(rl.outputs['Denoising Albedo'],dn.inputs['Albedo']);out=nt.nodes.new('CompositorNodeComposite');nt.links.new(dn.outputs['Image'],out.inputs[0])
sc['lookdev_revision']=3
bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')
