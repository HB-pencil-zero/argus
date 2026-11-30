import bpy,numpy as np,json
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
scene=bpy.context.scene
shards=[obj for obj in scene.objects if obj.name.startswith('Porcelain shard')]
local={}
scene.frame_set(1);graph=bpy.context.evaluated_depsgraph_get()
for obj in shards:
 evaluated=obj.evaluated_get(graph);coords=np.empty(len(evaluated.data.vertices)*3,dtype=np.float32);evaluated.data.vertices.foreach_get('co',coords);local[obj.name]=coords.reshape(-1,3)
records=[]
for frame in range(1,81):
 scene.frame_set(frame);graph=bpy.context.evaluated_depsgraph_get();all_points=[]
 for obj in shards:
  matrix=np.asarray(obj.evaluated_get(graph).matrix_world);all_points.append(local[obj.name]@matrix[:3,:3].T+matrix[:3,3])
 points=np.concatenate(all_points)
 # Report visible-mesh proximity to the original pedestal envelope, including its top cap.
 box_min=np.array([-1.195,-.335,0]);box_max=np.array([-.505,.335,.856])
 offset=np.maximum(np.maximum(box_min-points,points-box_max),0)
 distances=np.linalg.norm(offset,axis=1);index=np.argmin(distances)
 projected=world_to_camera_view(scene,scene.camera,Vector(points[index]))
 records.append({'frame':frame,'minimum_visible_mesh_pedestal_distance_m':float(distances[index]),'closest_vertex_world':points[index].tolist(),'closest_vertex_projected':list(projected)})
json.dump(records,open('out/camera_support_proximity.json','w'),indent=2)
for frame in [1,20,30,36,40,45,49,55,60,65,75]:print(records[frame-1],flush=True)
