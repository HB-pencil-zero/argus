import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);M.gpu();s=bpy.context.scene
v=next(o for o in s.objects if o.type=='VOLUME');m=v.data.materials[0];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
# Constant attribute string apparently multiplies the fixed Temperature by a missing grid.
p.inputs['Temperature Attribute'].default_value='';p.inputs['Temperature'].default_value=3000
p.inputs['Weight'].default_value=1
s.frame_set(61);s.render.filepath=str(R/'out/preview/blackbody_test.png');bpy.ops.render.render(write_still=True)
