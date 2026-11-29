import bpy,math,sys
from pathlib import Path
R=Path(__file__).resolve().parent;O=R/'out';bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
for ob in s.objects:
 if ob.name.startswith('Hearth broken char timber'):
  for p in ob.data.polygons:p.use_smooth=(p.material_index==0)
 if ob.name.startswith('F4 fractured bark plates'):
  for p in ob.data.polygons:p.use_smooth=True
mat=bpy.data.materials['F4 matte fractured charcoal outer plates']
for n in mat.node_tree.nodes:
 if n.type=='VALTORGB':n.color_ramp.elements[0].color=(.0018,.0016,.0014,1);n.color_ramp.elements[1].color=(.012,.009,.007,1)
# Bump is millimetric, with rough charcoal texture rather than broad plank highlights.
mat.node_tree.nodes.get('Principled BSDF').inputs['Specular IOR Level'].default_value=.22
# Camera-side endgrain stays dark char; splinter edges have real 2-3 cm depth.
p=bpy.data.materials['F4 splintered dark endgrain'].node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(.016,.009,.0045,1)
s['hearth_refinement_2']='Smooth circumferential normals while retaining broken ends and actual raised char plates; reduce char reflection'
bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
