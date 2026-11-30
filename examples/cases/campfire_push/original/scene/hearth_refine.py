import bpy,sys,math,random,json
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;O=R/'out';rng=random.Random(337)
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False);s=bpy.context.scene
root=bpy.data.objects['F4 reclined scanned root'];old=bpy.data.objects['F1 foreground scanned root'];root.rotation_euler=old.rotation_euler.copy();root.rotation_euler.x=math.radians(7);root.rotation_euler.y=math.radians(-9);root.rotation_euler.z+=.22;root.location=old.location.copy();root.location.z-=.11;root.location.x+=.10
mat=bpy.data.materials['F4 matte fractured charcoal outer plates'];n=mat.node_tree.nodes
for node in n:
 if node.type=='VALTORGB':node.color_ramp.elements[0].color=(.003,.0028,.0024,1);node.color_ramp.elements[1].color=(.019,.015,.012,1)
char=mat;ash=char.copy();ash.name='F4 occasional ash dusted plate'
for node in ash.node_tree.nodes:
 if node.type=='VALTORGB':node.color_ramp.elements[0].color=(.009,.009,.008,1);node.color_ramp.elements[1].color=(.07,.064,.055,1)
for i in range(4):
 ob=bpy.data.objects['Hearth broken char timber %02d'%i];bpy.context.view_layer.update();co=bpy.data.objects['Hearth recessed cracks %02d'%i];co.matrix_world=ob.matrix_world.copy()
 vs=[];fs=[]
 for poly in list(ob.data.polygons)[:220]:
  if poly.material_index==3:continue
  pts=[ob.data.vertices[k].co.copy() for k in poly.vertices];center=sum(pts,Vector())/4
  no=poly.normal.copy()
  for p in pts:
   q=center+(p-center)*rng.uniform(.84,.94)+no*rng.uniform(.001,.004);vs.append(q)
  a=len(vs)-4;fs.append((a,a+1,a+2,a+3))
 me=bpy.data.meshes.new('Inset real char plates');me.from_pydata(vs,[],fs);me.materials.append(char);me.materials.append(ash);me.update();o=bpy.data.objects.new('F4 fractured bark plates %02d'%i,me);bpy.data.collections['F4 Scan hearth replacement'].objects.link(o);o.matrix_world=ob.matrix_world.copy()
 for p in me.polygons:p.material_index=1 if rng.random()<.08 else 0
 solid=o.modifiers.new('Actual lifted brittle char edges','SOLIDIFY');solid.thickness=.0015
# Keep main collision geometry fixed after the launched bake. Added plates are <=4mm.
s['hearth_refinement_1']='Recessed root with minimal tilt; dark nonzero char and raised physical plates; fissures correctly transformed'
bpy.ops.wm.save_as_mainfile(filepath=str(O/'scene.blend'))
