import bpy, os, importlib.util
ROOT=os.path.dirname(os.path.abspath(__file__))
spec=importlib.util.spec_from_file_location('pipeline',ROOT+'/make_scene.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
s=p.configure();s.frame_set(240)
table=bpy.data.objects['Walnut tabletop | 2.35 x 1.90 meters'];m=table.data.materials[0].copy();table.data.materials[0]=m
n=m.node_tree.nodes;l=m.node_tree.links;bs=n.get('Principled BSDF');mode=os.environ['SURFACE_TEST']
if mode=='no_bump':
 for link in list(bs.inputs['Normal'].links):l.remove(link)
if mode=='flat_tangent':
 src=bs.inputs['Tangent'].links[0].from_socket
 separate=n.new('ShaderNodeSeparateXYZ');combine=n.new('ShaderNodeCombineXYZ')
 l.new(src,separate.inputs['Vector']);l.new(separate.outputs['X'],combine.inputs['X']);l.new(separate.outputs['Y'],combine.inputs['Y']);l.new(combine.outputs['Vector'],bs.inputs['Tangent'])
if mode=='smooth_coat':
 geo=n.new('ShaderNodeNewGeometry');l.new(geo.outputs['True Normal'],bs.inputs['Coat Normal'])
if mode=='isotropic':bs.inputs['Anisotropic'].default_value=0
os.makedirs(ROOT+'/out/preview/surface_test',exist_ok=True)
s.render.filepath=ROOT+'/out/preview/surface_test/'+mode+'.png';bpy.ops.render.render(write_still=True)
