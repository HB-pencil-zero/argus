import bpy,sys,math
sys.path.insert(0,'.')
from make_scene import OUT,ROOT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
# Extend existing forest-floor vertices without deleting any environment geometry.
g=bpy.data.objects['Undulating scanned forest floor']
for v in g.data.vertices:
 x,y,z=v.co
 if y>55:
  v.co.y=55+(y-55)*4
  v.co.z=z+(y-55)**2*.0004
 if abs(x)>38:v.co.x=math.copysign(38+(abs(x)-38)*4,x)
g.data.update()
# Smooth atmospheric continuation well beyond all visible terrain and trees.
fog=bpy.data.objects['Depth stratified twilight mist'];fog.dimensions=(500,700,100);fog.location=(0,260,44)
m=bpy.data.materials['Smooth blue atmospheric volume'];n=m.node_tree.nodes;l=m.node_tree.links
for node in n:
 if node.type=='MAP_RANGE' and node.inputs['To Max'].default_value>1:
  node.inputs['From Min'].default_value=12;node.inputs['From Max'].default_value=90;node.inputs['To Max'].default_value=10
# Narrow luminous flame cores and retain orange translucent fringes.
m=bpy.data.objects['Mantaflow VDB playback'].data.materials[0];n=m.node_tree.nodes
p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
p.inputs['Emission Strength'].links[0].from_node.inputs[1].default_value=4.5
p.inputs['Emission Strength'].links[0].from_node.inputs[0].links[0].from_node.inputs[1].default_value=2.8
p.inputs['Density'].links[0].from_node.inputs[1].default_value=2.0
for node in n:
 if node.type=='MAP_RANGE':node.inputs['To Min'].default_value=1000;node.inputs['To Max'].default_value=2150
# Reinstate two volume bounces, but avoid costly subvoxel stepping in the far haze.
s.cycles.volume_bounces=2;s.cycles.volume_step_rate=1.5
s['lookdev_iteration']=1;s.frame_set(61);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.render.filepath=str(OUT/'preview/refinement_1.png');bpy.ops.render.render(write_still=True)
