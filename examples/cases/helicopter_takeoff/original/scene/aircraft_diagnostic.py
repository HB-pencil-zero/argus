import bpy,sys,runpy,time
from pathlib import Path
root=Path(__file__).resolve().parent
ns=runpy.run_path(str(root/'make_scene.py'))
bpy.ops.wm.open_mainfile(filepath=str(root/'out/scene.blend'))
ns['setup_render'](48)
bpy.app.handlers.frame_change_pre.clear();bpy.app.handlers.frame_change_pre.append(ns['update_physics'])
s=bpy.context.scene;s.frame_set(160)
variant=sys.argv[-1]
fus=bpy.data.objects['Precision lofted cabin • glazed shell']
if variant=='gloss':
 m=ns['material']('Diagnostic neutral gloss',(.32,.32,.32),.25,.18)
 fus.data.materials[0]=m;fus.data.materials[1]=m
elif variant=='open':
 m=bpy.data.materials.new('Diagnostic invisible glazing');m.use_nodes=True;n=m.node_tree.nodes;n.clear();o=n.new('ShaderNodeOutputMaterial');p=n.new('ShaderNodeBsdfTransparent');m.node_tree.links.new(p.outputs[0],o.inputs['Surface']);fus.data.materials[2]=m
folder=root/'out/preview/baseline';folder.mkdir(exist_ok=True,parents=True)
s.render.filepath=str(folder/(variant+'.png'));bpy.ops.render.render(write_still=True)
