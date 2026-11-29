import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
for stage,filename in [('before','forest_set.blend'),('after','scene.blend')]:
 bpy.ops.wm.open_mainfile(filepath=str(R/'out'/filename),load_ui=False);s=bpy.context.scene;M.gpu();s.cycles.samples=1;s.cycles.use_adaptive_sampling=False;s.cycles.use_denoising=False;s.render.use_motion_blur=False;s.camera.data.dof.use_dof=False;s.world.use_nodes=False;s.world.color=(0,0,0);s.view_settings.view_transform='Standard';s.view_settings.look='None';s.view_settings.exposure=0;s.use_nodes=False
 black=bpy.data.materials.new('Boundary black');black.use_nodes=True;n=black.node_tree.nodes;n.clear();out=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(0,0,0,1);black.node_tree.links.new(e.outputs[0],out.inputs[0]);white=black.copy();white.node_tree.nodes.get('Emission').inputs[0].default_value=(1,1,1,1)
 for o in s.objects:
  if o.type in ['LIGHT','VOLUME'] or 'mist' in o.name.lower():o.hide_render=True
  if o.type=='MESH':
   hero=o.name.startswith(('Fire ring moss stone','Fractured charred pine log')) if stage=='before' else o.name.startswith(('Hearth weathered scan stone','Hearth broken char timber','F4 fractured bark plates'))
   for slot in o.material_slots:slot.link='OBJECT';slot.material=white if hero else black
 for i in [1,120,202,240]:
  s.frame_set(i+60);s.render.filepath=str(R/f'out/preview/boundary_masks/{stage}_{i:04d}.png');bpy.ops.render.render(write_still=True)
