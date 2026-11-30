"""Disposable copied-material ablations and frozen-camera emitter orbit."""
import bpy, os, math, importlib.util, json
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
spec=importlib.util.spec_from_file_location('pipeline', ROOT+'/make_scene.py')
pipeline=importlib.util.module_from_spec(spec);spec.loader.exec_module(pipeline)
s=pipeline.configure(); mode=os.environ.get('WOOD_MODE','original')
table=bpy.data.objects['Walnut tabletop | 2.35 x 1.90 meters']
original=table.data.materials[0];material=original.copy();table.data.materials[0]=material
p=material.node_tree.nodes.get('Principled BSDF');links=material.node_tree.links
if mode=='constant_albedo':
 for link in list(p.inputs['Base Color'].links):links.remove(link)
 p.inputs['Base Color'].default_value=(.115,.055,.027,1)
if mode=='constant_shading':
 for name in ['Normal','Roughness']:
  for link in list(p.inputs[name].links):links.remove(link)
 p.inputs['Roughness'].default_value=.31
if mode=='isotropic':p.inputs['Anisotropic'].default_value=0
folder=os.environ.get('WOOD_OUT',ROOT+'/out/preview/'+mode);os.makedirs(folder,exist_ok=True)
for obj in s.objects:obj.pass_index=0
table.pass_index=1;bpy.context.view_layer.use_pass_object_index=True
s.use_nodes=True;n=s.node_tree.nodes;l=s.node_tree.links;n.clear()
r=n.new('CompositorNodeRLayers');mask=n.new('CompositorNodeOutputFile');mask.base_path=folder+'/masks';mask.format.file_format='PNG';mask.format.color_mode='BW';mask.file_slots[0].path='mask_';l.new(r.outputs['IndexOB'],mask.inputs[0])
if mode.startswith('orbit'):
 for obj in s.objects:
  if obj.type=='LIGHT':obj.hide_render=True
 for name in ['Soft neutral reflection strip','Warm lamp bulb']:
  obj=bpy.data.objects.get(name)
  if obj:obj.hide_render=True
 for node in s.world.node_tree.nodes:
  if node.type=='BACKGROUND':node.inputs['Strength'].default_value=.025
 s.frame_set(240);target=Vector((-.6,0,0))
 emitter=pipeline.area('Diagnostic orbit AREA',(0,0,1),target,120,(1,.92,.8),.45,'RECTANGLE',.8)
 for i,angle in enumerate([25,95,165]):
  phi=math.radians(angle);emitter.location=target+Vector((.65*math.cos(phi),.65*math.sin(phi),.7));pipeline.aim(emitter,target)
  s.render.filepath=folder+'/orbit_%03d.png'%angle;bpy.ops.render.render(write_still=True)
  # Rename the repeated fixed-frame table mask for each orbit exposure.
  os.replace(folder+'/masks/mask_0240.png',folder+'/masks/mask_%03d.png'%angle)
else:
 for frame in [int(v) for v in os.environ.get('WOOD_FRAMES','1,120,240').split(',')]:
  s.frame_set(frame);s.render.filepath=folder+'/%04d.png'%frame;bpy.ops.render.render(write_still=True)
table.data.materials[0]=original
