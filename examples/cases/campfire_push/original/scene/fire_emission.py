import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'vdb_test.blend'));s=bpy.context.scene
m=bpy.data.materials['Baked combustion render shader'];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
for lk in list(p.inputs['Blackbody Intensity'].links):l.remove(lk)
p.inputs['Blackbody Intensity'].default_value=0
f=next(x for x in n if x.type=='ATTRIBUTE' and x.attribute_name=='flame_noise')
pow=n.new('ShaderNodeMath');pow.operation='POWER';pow.inputs[1].default_value=2;l.new(f.outputs['Fac'],pow.inputs[0]);mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=90;l.new(pow.outputs[0],mul.inputs[0]);l.new(mul.outputs[0],p.inputs['Emission Strength'])
t=next(x for x in n if x.type=='MAP_RANGE');t.inputs['To Min'].default_value=1100;t.inputs['To Max'].default_value=2900
bb=n.new('ShaderNodeBlackbody');l.new(t.outputs[0],bb.inputs[0]);l.new(bb.outputs[0],p.inputs['Emission Color'])
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'emission_test.blend'));gpu();s.render.filepath=str(OUT/'preview/emission_test.png');bpy.ops.render.render(write_still=True)
