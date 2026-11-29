import bpy, json, math, os
from mathutils import Vector
s=bpy.context.scene
objects=[o for o in s.objects if o.name.startswith(('Domino_','Branch0_','Branch1_')) and o.rigid_body]
keys=[o.name for o in objects if o.animation_data and o.animation_data.action]
s.frame_set(240)
fallen=[o for o in objects if (o.matrix_world.to_quaternion()@Vector((0,0,1))).z<.8]
ball=bpy.data.objects['FINISH | simulated steel marble'];cup=bpy.data.objects['FINISH | brass catching cup']
local=cup.matrix_world.inverted()@ball.matrix_world.translation
r={'active_dominoes':len(objects),'fallen_at_240':len(fallen),'dominoes_with_animation_actions':keys,'rigidbody_baked':s.rigidbody_world.point_cache.is_baked,'substeps_per_frame':s.rigidbody_world.substeps_per_frame,'solver_iterations':s.rigidbody_world.solver_iterations,'marble_in_cup_local_position':list(local),'marble_inside_cup_depth':0<float(local.z)<.067,'cycles_samples':s.cycles.samples,'transparent_max_bounces':s.cycles.transparent_max_bounces,'packed_images':[i.name for i in bpy.data.images if i.packed_file]}
assert len(objects)==357 and len(fallen)==357 and not keys and r['rigidbody_baked'] and r['marble_inside_cup_depth']
json.dump(r,open('out/delivery_validation.json','w'),indent=2);print(json.dumps(r,indent=2))
