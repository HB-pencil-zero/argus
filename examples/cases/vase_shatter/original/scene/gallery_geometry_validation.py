import bpy, json, os, hashlib
import numpy as np
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
scene=bpy.context.scene
scene.frame_set(1);bpy.context.view_layer.update()
audit=json.load(open(ROOT+'/out/gallery_asset_audit.json'))
low,high=np.asarray(audit['swept_shard_bounds_m'])
items=[]
for obj in scene.objects:
    if not obj.name.startswith('Gallery repair |'):continue
    box=np.asarray([obj.matrix_world@Vector(c) for c in obj.bound_box])
    minimum,maximum=box.min(0),box.max(0)
    intersect=bool(np.all(minimum<=high) and np.all(maximum>=low))
    items.append({'name':obj.name,'bounds_m':[minimum.tolist(),maximum.tolist()],'intersects_swept_shard_envelope':intersect,'rigid_body':bool(obj.rigid_body)})
assert not any(item['intersects_swept_shard_envelope'] for item in items)
assert not any(item['rigid_body'] for item in items)
scene.frame_set(240);graph=bpy.context.evaluated_depsgraph_get()
lowest=np.inf
for obj in scene.objects:
    if not obj.name.startswith('Porcelain shard'):continue
    evaluated=obj.evaluated_get(graph)
    for vertex in evaluated.data.vertices:lowest=min(lowest,(evaluated.matrix_world@vertex.co).z)
report={'new_construction_count':len(items),'new_geometry_outside_full_sequence_swept_envelope':True,'swept_shard_bounds_m':[low.tolist(),high.tolist()],'construction':items,'final_ceramic_floor_clearance_m':float(lowest),'gallery_revision':scene['gallery_repair_revision'],'gallery_dimensions_m':json.loads(scene['gallery_construction_dimensions_m']),'packed_images':[i.name for i in bpy.data.images if i.packed_file],'bounce_settings':{'transparent':scene.cycles.transparent_max_bounces,'glossy':scene.cycles.glossy_bounces,'transmission':scene.cycles.transmission_bounces,'volume':scene.cycles.volume_bounces},'fluid_domains':sum(bool(m.type=='FLUID' and m.fluid_type=='DOMAIN') for o in scene.objects for m in o.modifiers)}
scene.frame_set(1)
json.dump(report,open(ROOT+'/out/gallery_geometry_validation.json','w'),indent=2)
print('GEOMETRY VALIDATION',report['new_construction_count'],report['final_ceramic_floor_clearance_m'],flush=True)
# Read the supplied active physical source without running or changing its bake.
source=ROOT+'/out/physics_source.blend'
source_hash=hashlib.sha256(open(source,'rb').read()).hexdigest()
bpy.ops.wm.open_mainfile(filepath=source)
source_scene=bpy.context.scene
source_report={'file_sha256':source_hash,'rigid_bodies':sum(bool(o.rigid_body and o.rigid_body.type=='ACTIVE') for o in source_scene.objects),'constraints':sum(bool(o.rigid_body_constraint) for o in source_scene.objects),'substeps':source_scene.rigidbody_world.substeps_per_frame,'solver_iterations':source_scene.rigidbody_world.solver_iterations,'disk_cache_enabled':source_scene.rigidbody_world.point_cache.use_disk_cache,'passive_colliders':[o.name for o in source_scene.objects if o.rigid_body and o.rigid_body.type=='PASSIVE'],'fluid_domains':sum(bool(m.type=='FLUID' and m.fluid_type=='DOMAIN') for o in source_scene.objects for m in o.modifiers)}
json.dump(source_report,open(ROOT+'/out/gallery_source_physics_audit.json','w'),indent=2)
print('SOURCE PHYSICS',source_report,flush=True)
