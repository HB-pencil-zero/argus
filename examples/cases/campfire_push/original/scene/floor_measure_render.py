import bpy,sys,json
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;M.gpu()
g=bpy.data.objects['Undulating scanned forest floor'];at=g.data.attributes.new('pre_displacement_z','FLOAT','POINT')
for v in g.data.vertices:at.data[v.index].value=v.co.z
n=g.data.materials[0].node_tree.nodes;l=g.data.materials[0].node_tree.links
geo=n.new('ShaderNodeNewGeometry');sep=n.new('ShaderNodeSeparateXYZ');l.new(geo.outputs['Position'],sep.inputs[0]);a=n.new('ShaderNodeAttribute');a.attribute_name='pre_displacement_z';sub=n.new('ShaderNodeMath');sub.operation='SUBTRACT';l.new(sep.outputs['Z'],sub.inputs[0]);l.new(a.outputs['Fac'],sub.inputs[1]);ab=n.new('ShaderNodeMath');ab.operation='ABSOLUTE';l.new(sub.outputs[0],ab.inputs[0]);gt=n.new('ShaderNodeMath');gt.operation='GREATER_THAN';gt.inputs[1].default_value=.01;l.new(ab.outputs[0],gt.inputs[0]);out=n.new('ShaderNodeOutputAOV');out.name='VisibleRelief';out.aov_name='VisibleRelief';l.new(gt.outputs[0],out.inputs['Value']);av=s.view_layers[0].aovs.add();av.name='VisibleRelief';av.type='VALUE'
s.use_nodes=True;cn=s.node_tree.nodes;cl=s.node_tree.links;rl=next(x for x in cn if x.type=='R_LAYERS');fo=cn.new('CompositorNodeOutputFile');fo.base_path=str(R/'out/preview/coverage');fo.file_slots[0].path='relief_';fo.format.file_format='PNG';fo.format.color_mode='BW';fo.format.color_depth='8';cl.new(rl.outputs['VisibleRelief'],fo.inputs[0])
s.frame_set(180);s.render.filepath=str(R/'out/preview/coverage/measured_0120.png');bpy.ops.render.render(write_still=True)
