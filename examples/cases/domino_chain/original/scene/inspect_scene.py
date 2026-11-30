import bpy,json
from mathutils import Vector
s=bpy.context.scene
r={'cache_is_baked':s.rigidbody_world.point_cache.is_baked,'domino_count':len([o for o in s.objects if o.rigid_body and o.rigid_body.type=='ACTIVE'])-1,'resolution':[s.render.resolution_x,s.render.resolution_y],'samples':s.cycles.samples,'frames':[]}
for f in [1,80,160,240]:
 s.frame_set(f);r['frames'].append({'frame':f,'last_up':list(bpy.data.objects['Domino_306'].matrix_world.to_quaternion()@Vector((0,0,1))),'ball':list(bpy.data.objects['FINISH | simulated steel marble'].matrix_world.translation)})
print(json.dumps(r,indent=2))
json.dump(r,open('out/reload_validation.json','w'),indent=2)
