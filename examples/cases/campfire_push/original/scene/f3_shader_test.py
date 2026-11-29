import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
v=next(o for o in s.objects if o.type=='VOLUME');v.data.grids.load();print('VOLUME',v.name,v.hide_render,v.data.filepath,[(g.name,g.data_type) for g in v.data.grids],flush=True)
m=v.data.materials[0];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
f=n.get('flame');mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=6;l.new(f.outputs['Fac'],mul.inputs[0]);l.new(mul.outputs[0],p.inputs['Emission Strength']);p.inputs['Emission Color'].default_value=(1,.2,.015,1)
s.frame_set(61);s.render.filepath=str(R/'out/preview/shader_test.png');bpy.ops.render.render(write_still=True)
