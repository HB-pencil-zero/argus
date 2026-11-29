import bpy,sys
sys.path.insert(0,'.')
from make_scene import OUT,gpu,aim
bpy.ops.wm.open_mainfile(filepath=str(OUT/'scene.blend'),load_ui=False);s=bpy.context.scene
# Lower viewing axis brings the extended ground naturally through the top edge.
cam=s.camera
for fr,loc,target in [(61,(3.35,-7.4,2.25),(.50,.35,.57)),(300,(2.75,-6.25,2.0),(.48,.35,.66))]:
 cam.location=loc;aim(cam,target);cam.keyframe_insert('location',frame=fr);cam.keyframe_insert('rotation_euler',frame=fr)
for fc in cam.animation_data.action.fcurves:
 for k in fc.keyframe_points:k.interpolation='LINEAR'
for n in s.world.node_tree.nodes:
 if n.type=='BACKGROUND' and not n.inputs['Color'].is_linked:n.inputs['Strength'].default_value=.65
v=bpy.data.objects['Mantaflow VDB playback'].data;v.filepath=str(OUT/'fire_refined/fire_0001.vdb')
s.frame_set(61);gpu();s.render.filepath=str(OUT/'preview/refined_sim_test.png');bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene.blend'))
