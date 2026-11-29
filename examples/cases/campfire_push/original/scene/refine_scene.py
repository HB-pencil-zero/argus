import bpy,sys,math
sys.path.insert(0,'.')
from make_scene import OUT,load_objects,instance,gpu,aim
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
old=bpy.data.objects.get('Real 3D Mantaflow fire and wind-drifting smoke');fm=old.data.materials[0];bpy.data.objects.remove(old,do_unlink=True)
with bpy.data.libraries.load(str(OUT/'simulation.blend'),link=False) as (src,dst):dst.objects=['Mantaflow Fire Smoke Domain']
o=dst.objects[0];s.collection.objects.link(o);o.name='Real Mantaflow combustion domain';o.data.materials.clear();o.data.materials.append(fm);d=o.modifiers[0].domain_settings;d.cache_directory=str(OUT/'cache');d.cache_frame_offset=0
for offset in [0,60,-60]:
 d.cache_frame_offset=offset;s.frame_set(1);bpy.context.view_layer.update();print('OFFSET TEST',offset,tuple(o.dimensions),flush=True)
d.cache_frame_offset=0
n=fm.node_tree.nodes;l=fm.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME');p.inputs['Blackbody Tint'].default_value=(1,1,1,1)
f=next(x for x in n if x.type=='ATTRIBUTE' and x.attribute_name=='flame')
t=n.new('ShaderNodeMapRange');t.inputs['From Min'].default_value=0;t.inputs['From Max'].default_value=1;t.inputs['To Min'].default_value=1150;t.inputs['To Max'].default_value=2050;l.new(f.outputs['Fac'],t.inputs[0]);l.new(t.outputs[0],p.inputs['Temperature'])
# darker char and ash, more restrained practical light
p=bpy.data.materials['Scanned bark carbonized with glowing fissures'].node_tree.nodes.get('Principled BSDF');p.inputs['Emission Strength'].default_value=.35
r=next(n for n in bpy.data.materials['Grey wood ash and charcoal earth'].node_tree.nodes if n.type=='VALTORGB');r.color_ramp.elements[1].color=(.05,.043,.037,1)
for ob in s.objects:
 if ob.type=='LIGHT' and ob.name.startswith('Flickering'):
  for fc in ob.data.animation_data.action.fcurves:
   for k in fc.keyframe_points:k.co.y*=.65;k.handle_left.y*=.65;k.handle_right.y*=.65
s.view_settings.exposure=0
bpy.data.lights['Soft twilight canopy fill'].energy=230
fm=bpy.data.materials['Smooth blue atmospheric volume'];r=next(n for n in fm.node_tree.nodes if n.type=='MAP_RANGE');r.inputs['To Min'].default_value=.013;r.inputs['To Max'].default_value=.003
src=load_objects('pine_tree_01',['pine_tree_01_trunk_b'])[0];ob=instance(src,'Close left pine trunk framing anchor',(1.0,-4.3,-.05),1.0,1.1)
# near tufts catch a few warm highlights and delineate foreground
src=load_objects('grass_medium_02',['grass_medium_02_e'])[0]
for i in range(14):
 x=2.6+(i%5)*.15;y=-3.0+(i//5)*.17;instance(src,'Foreground grass fringe %02d'%i,(x,y,0),.8+(i%3)*.2,i*1.7)
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
# interim diagnostic uses an available sim frame while full bake continues
s.frame_set(30);s.render.filepath=str(OUT/'preview/fire_test.png');gpu();bpy.ops.render.render(write_still=True)
