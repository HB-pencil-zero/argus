import bpy,math
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';A=Path('@ARGUS_ASSETS@/sky/models/pine_tree_01/textures')
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
# Use supplied pine bark photographs on the new metric timber shells.
for name in ['F4 matte fractured charcoal outer plates','F4 occasional ash dusted plate']:
 m=bpy.data.materials[name];n=m.node_tree.nodes;l=m.node_tree.links;p=n.get('Principled BSDF');tc=n.new('ShaderNodeTexCoord');sep=n.new('ShaderNodeSeparateXYZ');l.new(tc.outputs['Object'],sep.inputs[0]);comb=n.new('ShaderNodeCombineXYZ');l.new(sep.outputs['Y'],comb.inputs['X']);l.new(sep.outputs['Z'],comb.inputs['Y']);l.new(sep.outputs['X'],comb.inputs['Z'])
 scale=n.new('ShaderNodeVectorMath');scale.operation='MULTIPLY';scale.inputs[1].default_value=(3.5,3.5,1.4);l.new(comb.outputs[0],scale.inputs[0]);t=n.new('ShaderNodeTexImage');t.image=bpy.data.images.load(str(A/'pine_tree_01_bark_diff_1k.png'),check_existing=True);t.projection='BOX';t.projection_blend=.3;l.new(scale.outputs[0],t.inputs['Vector'])
 mix=n.new('ShaderNodeMixRGB');mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1;mix.inputs[2].default_value=(.06,.055,.05,1) if 'matte' in name else (.17,.16,.15,1);l.new(t.outputs[0],mix.inputs[1]);l.new(mix.outputs[0],p.inputs['Base Color'])
 t=n.new('ShaderNodeTexImage');t.image=bpy.data.images.load(str(A/'pine_tree_01_bark_disp_1k.png'),check_existing=True);t.image.colorspace_settings.name='Non-Color';t.projection='BOX';t.projection_blend=.3;l.new(scale.outputs[0],t.inputs['Vector']);b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=.8;b.inputs['Distance'].default_value=.004;l.new(t.outputs[0],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal'])
# Millimetre-to-centimetre consumption is subtractive, within the baked convex proxy.
for o in s.objects:
 if o.name.startswith(('Hearth broken char timber','F4 fractured bark plates','Hearth recessed cracks')):
  for v in o.data.vertices:
   x,y,z=v.co;erosion=.035+.09*(.5+.5*math.sin(34*x+4*math.atan2(z,y)))**5
   v.co.y*=1-erosion;v.co.z*=1-erosion
  o.data.update()
s['hearth_refinement_3']='Scanned bark coloration and 4mm relief, subtractive char consumption inside collision hulls'
bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
