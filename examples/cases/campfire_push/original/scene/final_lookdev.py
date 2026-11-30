import bpy,sys,math
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'emission_test.blend'));s=bpy.context.scene
ob=bpy.data.objects['Mantaflow VDB playback'];ob.data.filepath=str(OUT/'fire_vdb/fire_0001.vdb');ob.data.frame_offset=0;ob.data.frame_duration=240;ob.location=(0,0,0);ob.scale=(1,1,1);ob.data.velocity_grid=''
m=ob.data.materials[0];m.cycles.volume_interpolation='LINEAR'
for n in m.node_tree.nodes:
 if n.type=='ATTRIBUTE':n.attribute_name=n.attribute_name.replace('_noise','')
# Remove invisible unused legacy blackbody links: final emission is physically colored by temperature and driven solely by the simulated flame grid.
p=next(n for n in m.node_tree.nodes if n.type=='PRINCIPLED_VOLUME');p.inputs['Color'].default_value=(.28,.30,.33,1)
# muted charred wood, retaining scanned bark
m=bpy.data.materials['Scanned bark carbonized with glowing fissures'];p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Strength'].default_value=.06
mix=next(n for n in m.node_tree.nodes if n.type=='MIX_RGB');mix.inputs[2].default_value=(.025,.023,.022,1)
# blue hour camera sky, retain HDR for ambient illumination
n=s.world.node_tree.nodes;l=s.world.node_tree.links;out=next(x for x in n if x.type=='OUTPUT_WORLD');old=out.inputs[0].links[0].from_socket
path=n.new('ShaderNodeLightPath');bg=n.new('ShaderNodeBackground');bg.inputs['Color'].default_value=(.025,.055,.12,1);bg.inputs['Strength'].default_value=.4
mix=n.new('ShaderNodeMixShader');l.new(path.outputs['Is Camera Ray'],mix.inputs[0]);l.new(old,mix.inputs[1]);l.new(bg.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],out.inputs[0])
# smooth advecting modulation in true 3D ground haze
m=bpy.data.materials['Smooth blue atmospheric volume'];n=m.node_tree.nodes;l=m.node_tree.links;p=next(x for x in n if x.type=='PRINCIPLED_VOLUME');height=next(x for x in n if x.type=='MAP_RANGE');geo=next(x for x in n if x.type=='NEW_GEOMETRY')
add=n.new('ShaderNodeVectorMath');add.operation='ADD';l.new(geo.outputs['Position'],add.inputs[0])
for frame,offset in [(1,(0,0,0)),(240,(1.25,.2,0))]:add.inputs[1].default_value=offset;add.inputs[1].keyframe_insert('default_value',frame=frame)
noise=n.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.32;noise.inputs['Detail'].default_value=2;l.new(add.outputs[0],noise.inputs['Vector'])
ma=n.new('ShaderNodeMath');ma.operation='MULTIPLY_ADD';ma.inputs[1].default_value=.65;ma.inputs[2].default_value=.55;l.new(noise.outputs['Fac'],ma.inputs[0]);mu=n.new('ShaderNodeMath');mu.operation='MULTIPLY';l.new(height.outputs[0],mu.inputs[0]);l.new(ma.outputs[0],mu.inputs[1]);l.new(mu.outputs[0],p.inputs['Density'])
s['lookdev_iteration']=3;s['simulation']='300-frame true Mantaflow combustion, 60-frame preroll; stable physical-coordinate VDB shot cache with base/wavelet resampling'
s.frame_set(1);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
s.render.filepath=str(OUT/'preview/processed_test.png');bpy.ops.render.render(write_still=True)
