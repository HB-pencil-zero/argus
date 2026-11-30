import bpy,os,json
sc=bpy.context.scene
count=0
for obj in sc.objects:
 if not obj.name.startswith('Porcelain shard') or not obj.animation_data:continue
 action=obj.animation_data.action
 if action and action.slots:
  obj.animation_data.action_slot=action.slots[0];count+=1
print('BOUND',count,flush=True)
sc.frame_set(240);bpy.context.view_layer.update()
shards=[o for o in sc.objects if o.name.startswith('Porcelain shard')]
print('FLOOR',min((o.matrix_world@v.co).z for o in shards for v in o.data.vertices),flush=True)
sc.frame_set(1);bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=os.path.dirname(os.path.abspath(__file__))+'/out/scene.blend')
