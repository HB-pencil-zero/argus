import bpy,runpy,sys,numpy as np
from pathlib import Path
root=Path(__file__).resolve().parent
api=runpy.run_path(str(root/'make_scene.py'));api['gpu']()
s=bpy.context.scene
s.cycles.samples=8;s.render.use_motion_blur=False;s.camera.data.dof.use_dof=False
s.render.use_persistent_data=True
s.view_settings.view_transform='Standard';s.view_settings.look='None';s.view_settings.exposure=0
s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=0
materials=[]
for color in [0,1]:
 mat=bpy.data.materials.new('Temporary crown mask '+str(color));mat.use_nodes=True;nt=mat.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputMaterial');em=nt.nodes.new('ShaderNodeEmission');em.inputs['Color'].default_value=(color,color,color,1);nt.links.new(em.outputs[0],out.inputs['Surface']);materials.append(mat)
for ob in bpy.data.objects:
 if ob.type=='LIGHT':ob.hide_render=True
 if ob.type=='VOLUME' or ob.name=='Distance only aerial haze':ob.hide_render=True
 if hasattr(ob.data,'materials'):
  for i in range(len(ob.data.materials)):ob.data.materials[i]=materials[int(ob.name.startswith('Botanical'))]
folder=root/'out/preview/masks'
if '--boundary' in sys.argv:
 for ob in bpy.data.objects:
  if hasattr(ob.data,'materials'):
   for i in range(len(ob.data.materials)):ob.data.materials[i]=materials[0]
 marker=bpy.data.materials.new('Temporary boundary visibility probe');marker.use_nodes=True
 nt=marker.node_tree;nt.nodes.clear();out=nt.nodes.new('ShaderNodeOutputMaterial');em=nt.nodes.new('ShaderNodeEmission');em.inputs['Color'].default_value=(1,0,0,1);nt.links.new(em.outputs[0],out.inputs['Surface'])
 coords=[(float(x),100,float(api['terrain'](x,100))+0.04) for x in np.linspace(-80,80,1200)]
 coords += [(80,float(y),float(api['terrain'](80,y))+0.04) for y in np.linspace(100,-40,1200)]
 api['curve']('Temporary raw field boundary probe',coords,0.04,marker)
 folder=root/'out/preview/boundary_probe'
folder.mkdir(parents=True,exist_ok=True)
for f in [1,240]:
 s.frame_set(f);s.render.filepath=str(folder/f'{f:04d}.png');bpy.ops.render.render(write_still=True)
