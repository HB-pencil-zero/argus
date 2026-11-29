import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu
bpy.ops.wm.open_mainfile(filepath=str(OUT/'emission_test.blend'));s=bpy.context.scene
ob=bpy.data.objects['Mantaflow VDB playback'];ob.scale=(3.6/(69*5.4/104),3.6/(69*5.4/104),1);ob.data.filepath=str(OUT/'cache/data/fluid_data_0001.vdb')
m=ob.data.materials[0]
for n in m.node_tree.nodes:
 if n.type=='ATTRIBUTE':n.attribute_name=n.attribute_name.replace('_noise','')
m.cycles.volume_interpolation='CUBIC'
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'base_test.blend'));gpu();s.render.filepath=str(OUT/'preview/base_test.png');bpy.ops.render.render(write_still=True)
