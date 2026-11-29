import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'));s=bpy.context.scene
native=bpy.data.objects['Real Mantaflow combustion domain'];native.hide_render=True;native.hide_viewport=True
v=bpy.data.volumes.new('Baked Mantaflow wavelet fields');v.filepath=str(OUT/'cache/noise/fluid_noise_0001.vdb');v.is_sequence=True;v.frame_duration=300;v.frame_start=1;v.frame_offset=60
ob=bpy.data.objects.new('Mantaflow VDB playback',v);s.collection.objects.link(ob);ob.scale=(2/3,2/3,5.4/104/.0782608687877655);ob.location=(-1.8,-1.8,-.1)
m=bpy.data.materials['Physical fire volume from Mantaflow grids'].copy();m.name='Baked combustion render shader';v.materials.append(m)
for n in m.node_tree.nodes:
 if n.type=='ATTRIBUTE':n.attribute_name+='_noise'
s.frame_set(1);gpu();bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'vdb_test.blend'));s.render.filepath=str(OUT/'preview/vdb_test.png');bpy.ops.render.render(write_still=True)
