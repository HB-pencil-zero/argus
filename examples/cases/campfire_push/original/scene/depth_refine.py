import bpy,sys,random
sys.path.insert(0,'.')
from make_scene import OUT,load_objects,instance,terrain_z,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
# Remove the terminal edge of the ground and carry the woodland vista beyond 130 m.
g=bpy.data.objects['Undulating scanned forest floor']
for j in range(161):
 for i in range(161):
  x=-60+i*.75;y=-20+j;g.data.vertices[j*161+i].co=(x,y,terrain_z(x,y))
g.data.update()
random.seed(732);trees=load_objects('pine_tree_01',['pine_tree_01_b_LOD2','pine_tree_01_c_LOD2'])
for i in range(100):
 x=random.uniform(-55,55);y=random.uniform(65,140);instance(random.choice(trees),'Distant blue woodland %03d'%i,(x,y,terrain_z(x,y)-.1),random.uniform(.9,1.3),random.random()*6.28)
fog=bpy.data.objects['Depth stratified twilight mist'];fog.dimensions=(180,230,36);fog.location=(0,90,14)
m=bpy.data.materials['Smooth blue atmospheric volume'];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME');old=p.inputs['Density'].links[0].from_socket;sep=next(x for x in n if x.type=='SEPXYZ');ma=n.new('ShaderNodeMapRange');ma.inputs['From Min'].default_value=5;ma.inputs['From Max'].default_value=100;ma.inputs['To Min'].default_value=1;ma.inputs['To Max'].default_value=2.5;l.new(sep.outputs['Y'],ma.inputs[0]);mu=n.new('ShaderNodeMath');mu.operation='MULTIPLY';l.new(old,mu.inputs[0]);l.new(ma.outputs[0],mu.inputs[1]);l.new(mu.outputs[0],p.inputs['Density'])
rock=load_objects('rock_moss_set_01',['rock_moss_set_01_rock03'])[0];x,y=2.7,-2.1;instance(rock,'Near moss rock framing right',(x,y,terrain_z(x,y)-.03),.25,.9)
gras=load_objects('grass_medium_02',['grass_medium_02_c','grass_medium_02_e'])
for i in range(14):
 x=2.4+random.uniform(-.35,.5);y=-1.8+random.uniform(-.4,.4);instance(random.choice(gras),'Near rock grasses %d'%i,(x,y,terrain_z(x,y)),random.uniform(.8,1.2),random.random()*6.28)
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'));print('DEPTH REFINEMENT SAVED',flush=True)
