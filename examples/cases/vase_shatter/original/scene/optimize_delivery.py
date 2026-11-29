import bpy,os
sc=bpy.context.scene
sc.cycles.volume_step_rate=4
sc.cycles.samples=48
sc.cycles.adaptive_threshold=.03
sc.render.use_persistent_data=True
mat=bpy.data.materials['Airborne porcelain powder | eroded 3D density']
# End the fading powder at 7.7 seconds instead of marching invisible bounds to 9.4 s.
fc=mat.node_tree.animation_data.action.fcurves[0]
for idx in range(len(fc.keyframe_points)-1,-1,-1):
 if fc.keyframe_points[idx].co.x>=175:fc.keyframe_points.remove(fc.keyframe_points[idx])
fc.keyframe_points.insert(175,.05);fc.keyframe_points.insert(185,0);fc.keyframe_points.insert(240,0)
for k in fc.keyframe_points:k.interpolation='LINEAR'
for o in bpy.data.objects:
 if o.name.startswith('Porcelain dust puff'):
  for fc2 in o.animation_data.action.fcurves:
   if fc2.data_path=='hide_render':
    for idx in range(len(fc2.keyframe_points)-1,-1,-1):
     if fc2.keyframe_points[idx].co.x>87:fc2.keyframe_points.remove(fc2.keyframe_points[idx])
  o.hide_render=False;o.keyframe_insert('hide_render',frame=185);o.hide_render=True;o.keyframe_insert('hide_render',frame=186)
sc['delivery_optimization']='48 samples; OPTIX plus compositor OIDN; volume step rate 4; powder fades to zero at frame 185; persistent data.'
sc.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')
