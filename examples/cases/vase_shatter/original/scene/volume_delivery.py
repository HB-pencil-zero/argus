import bpy,os
sc=bpy.context.scene;sc.cycles.volume_step_rate=12;sc.cycles.samples=48;sc.cycles.adaptive_threshold=.03
sc['delivery_volume_step_rate']=12
material=bpy.data.materials['Airborne porcelain powder | eroded 3D density']
for curve in material.node_tree.animation_data.action.fcurves:
 for key in curve.keyframe_points:
  if key.co.x>=175:key.co.y=.05 if key.co.x==175 else 0
for obj in sc.objects:
 if obj.name.startswith('Porcelain dust puff'):
  for curve in obj.animation_data.action.fcurves:
   if curve.data_path=='hide_render':
    for key in curve.keyframe_points:
     if key.co.x>=175:key.co.y=1
  obj.hide_render=True;obj.keyframe_insert('hide_render',frame=175)
sc['dust_delivery_end_frame']=174
sc.frame_set(1);bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')
