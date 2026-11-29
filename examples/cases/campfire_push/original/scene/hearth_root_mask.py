import bpy,sys
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R));import make_scene as M
bpy.ops.wm.open_mainfile(filepath=str(R/'out/scene.blend'),load_ui=False);s=bpy.context.scene;M.gpu();s.cycles.samples=1;s.cycles.use_adaptive_sampling=False;s.cycles.use_denoising=False;s.render.use_motion_blur=False;s.camera.data.dof.use_dof=False;s.world.color=(0,0,0);s.world.use_nodes=False;s.view_settings.view_transform='Standard';s.view_settings.look='None';s.view_settings.exposure=0;s.use_nodes=False
for o in s.objects:
 if o.type in ['LIGHT','VOLUME'] or 'mist' in o.name.lower():o.hide_render=True
black=bpy.data.materials.new('Mask black');black.use_nodes=True;n=black.node_tree.nodes;n.clear();out=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(0,0,0,1);black.node_tree.links.new(e.outputs[0],out.inputs[0]);white=black.copy();white.name='Mask white';white.node_tree.nodes.get('Emission').inputs[0].default_value=(1,1,1,1)
for o in s.objects:
 if o.type=='MESH':
  for slot in o.material_slots:slot.link='OBJECT';slot.material=black
root=bpy.data.objects['F4 reclined scanned root'];root.data=root.data.copy();root.data.materials.clear();root.data.materials.append(black);root.data.materials.append(white)
for slot in root.material_slots:slot.link='DATA'
for p in root.data.polygons:p.material_index=1 if p.normal.z>.6 and p.center.z>.1 and p.center.xy.length<.36 else 0
for fr in [61,180,262,300]:
 s.frame_set(fr);s.render.filepath=str(R/f'out/preview/root_masks/{fr-60:04d}.png');bpy.ops.render.render(write_still=True)
