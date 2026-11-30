import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene
v=next(o for o in s.objects if o.type=='VOLUME');m=v.data.materials[0];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
for lk in list(p.inputs['Blackbody Intensity'].links):l.remove(lk)
p.inputs['Blackbody Intensity'].default_value=0
# VDB has physical flame and density only; use explicit calibrated blackbody color.
remap=n.get('Resolved combustion threshold');remap.inputs['From Min'].default_value=.16;remap.inputs['From Max'].default_value=.85
pow=n.new('ShaderNodeMath');pow.operation='POWER';pow.inputs[1].default_value=2;l.new(remap.outputs[0],pow.inputs[0])
strength=n.new('ShaderNodeMath');strength.operation='MULTIPLY';strength.inputs[1].default_value=12;l.new(pow.outputs[0],strength.inputs[0]);l.new(strength.outputs[0],p.inputs['Emission Strength'])
bb=n.new('ShaderNodeBlackbody');bb.inputs[0].default_value=1850;l.new(bb.outputs[0],p.inputs['Emission Color'])
n.get('Independent smoke density').inputs[1].default_value=1.0
bpy.data.lights['Cool smoke grazing rim'].energy=700
s['f3_shader_note']='Explicit flame-grid transfer to blackbody-colored emission because fixed-temperature Principled blackbody gave invisible emission on these VDB grids; no procedural flame silhouette.'
s.frame_set(61);bpy.ops.wm.save_as_mainfile(filepath=str(R/'out/scene.blend'))
