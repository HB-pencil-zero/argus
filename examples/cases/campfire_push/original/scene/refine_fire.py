import bpy,sys,math,random
sys.path.insert(0,'.')
from make_scene import OUT,gpu,load_objects,instance,terrain_z
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
m=bpy.data.materials['Physical fire volume from Mantaflow grids'];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME')
f=next(x for x in n if x.type=='ATTRIBUTE' and x.attribute_name=='flame');den=next(x for x in n if x.type=='ATTRIBUTE' and x.attribute_name=='density')
for lk in list(p.inputs['Density'].links):l.remove(lk)
mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';mult.inputs[1].default_value=.18;l.new(den.outputs['Fac'],mult.inputs[0]);l.new(mult.outputs[0],p.inputs['Density'])
for lk in list(p.inputs['Blackbody Intensity'].links):l.remove(lk)
pow=n.new('ShaderNodeMath');pow.operation='POWER';pow.inputs[1].default_value=2.4;l.new(f.outputs['Fac'],pow.inputs[0]);l.new(pow.outputs[0],p.inputs['Blackbody Intensity'])
t=next(x for x in n if x.type=='MAP_RANGE');t.inputs['To Min'].default_value=1300;t.inputs['To Max'].default_value=2600
p.inputs['Anisotropy'].default_value=.0
s.cycles.volume_step_rate=1.5;s.cycles.volume_bounces=1
# cluster grass close enough to firelight to read clearly
random.seed(91);gs=load_objects('grass_medium_02',['grass_medium_02_b','grass_medium_02_c','grass_medium_02_e'])
for i in range(110):
 a=random.random()*6.28;r=random.uniform(1.4,3.8);x=r*math.cos(a);y=r*math.sin(a)
 instance(random.choice(gs),'Firelight grass cluster %03d'%i,(x,y,terrain_z(x,y)),random.uniform(.75,1.3),random.random()*6.28)
p=bpy.data.materials['Banked ember coals'].node_tree.nodes.get('Principled BSDF');p.inputs['Emission Strength'].default_value=.18
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.frame_set(40);s.render.filepath=str(OUT/'preview/fire_test2.png');gpu();bpy.ops.render.render(write_still=True)
