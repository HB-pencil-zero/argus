import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;M.gpu()
s.cycles.samples=1;s.cycles.adaptive_min_samples=1;s.cycles.use_denoising=False;s.render.use_motion_blur=False;s.camera.data.dof.use_dof=False
s.view_settings.view_transform='Standard';s.view_settings.look='None';s.view_settings.exposure=0
s.view_layers[0].use_pass_object_index=True;s.use_nodes=True;n=s.node_tree.nodes;n.clear();l=s.node_tree.links
rl=n.new('CompositorNodeRLayers');mask=n.new('CompositorNodeIDMask');mask.index=7;mask.use_antialiasing=True;l.new(rl.outputs['IndexOB'],mask.inputs[0]);out=n.new('CompositorNodeComposite');l.new(mask.outputs[0],out.inputs[0])
for o in s.objects:
 o.pass_index=0
 if o.name in ['F1 foreground scanned root','F1 fallen scanned limb toward hearth'] or (o.name.startswith('F1 root and grove contact grass') and int(o.name.rsplit(' ',1)[1])<75):o.pass_index=7
 if o.type=='VOLUME' or o.name=='Depth stratified twilight mist':o.hide_render=True
for i in [1,120,240]:
 s.frame_set(i+60);s.render.filepath=str(R/f'out/preview/masks/{i:04d}.png');bpy.ops.render.render(write_still=True)
