import bpy,os,sys,json,hashlib
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
ROOT=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,ROOT)
scene=bpy.context.scene
shards=[obj for obj in scene.objects if obj.name.startswith('Porcelain shard')]
records=[];camera_digest=hashlib.sha256();focus_digest=hashlib.sha256()
for frame in range(1,241):
    scene.frame_set(frame)
    graph=bpy.context.evaluated_depsgraph_get()
    camera=scene.camera.evaluated_get(graph)
    focus=scene.camera.data.dof.focus_object.evaluated_get(graph)
    camera_digest.update(np.asarray(camera.matrix_world,dtype=np.float64).tobytes())
    camera_digest.update(np.asarray([scene.camera.data.shift_x],dtype=np.float64).tobytes())
    focus_digest.update(np.asarray(focus.matrix_world,dtype=np.float64).tobytes())
    points=[]
    for obj in shards:
        evaluated=obj.evaluated_get(graph)
        matrix=np.asarray(evaluated.matrix_world)
        points.append(np.asarray(evaluated.bound_box)@matrix[:3,:3].T+matrix[:3,3])
    points=np.concatenate(points)
    view=np.asarray(camera.matrix_world.inverted())
    local=points@view[:3,:3].T+view[:3,3]
    projection=np.asarray(camera.calc_matrix_camera(graph,x=1280,y=720,scale_x=1,scale_y=1))
    clip=np.column_stack([local,np.ones(len(local))])@projection.T
    projected=clip[:,:2]/clip[:,3:4]*.5+.5
    bounds=[float(projected[:,0].min()),float(projected[:,0].max()),float(projected[:,1].min()),float(projected[:,1].max())]
    records.append({'frame':frame,'conservative_bbox':bounds,'camera':np.asarray(camera.matrix_world).tolist(),'focus':list(focus.location),'shift_x':scene.camera.data.shift_x,'world_min_z':float(points[:,2].min())})
json.dump(records,open(ROOT+'/out/camera_all_frame_envelope.json','w'),indent=2)
minimum_margin=min(min(r['conservative_bbox'][0],1-r['conservative_bbox'][1],r['conservative_bbox'][2],1-r['conservative_bbox'][3]) for r in records)
held=all(r['camera']==records[79]['camera'] and r['focus']==records[79]['focus'] and r['shift_x']==records[79]['shift_x'] for r in records[79:])
scene.frame_set(240)
graph=bpy.context.evaluated_depsgraph_get()
final_clearance=min((obj.evaluated_get(graph).matrix_world@vertex.co).z for obj in shards for vertex in obj.evaluated_get(graph).data.vertices)
scene.frame_set(1)
graph=bpy.context.evaluated_depsgraph_get()
return_obj=bpy.data.objects['Shot framing return | render only']
return_bounds=[world_to_camera_view(scene,scene.camera,return_obj.matrix_world@Vector(corner)) for corner in return_obj.bound_box]
report={'all_240_frames_contained':minimum_margin>=.1,'minimum_conservative_image_margin':minimum_margin,'camera_and_focus_constant_from_80_to_240':held,'final_clearance_m':final_clearance,'camera_hash':camera_digest.hexdigest(),'focus_hash':focus_digest.hexdigest(),'framing_return_opening_x_bounds':[min(p.x for p in return_bounds),max(p.x for p in return_bounds)],'decorated_surface_focus_object':scene.camera.data.dof.focus_object.name,'aperture':scene.camera.data.dof.aperture_fstop,'lens_mm':scene.camera.data.lens,'sensor_fit':scene.camera.data.sensor_fit,'transition_end':scene.get('camera_transition_end_frame'),'dolly_displacement_m':scene.get('camera_dolly_displacement_m')}
# Reapply the reusable entry without touching the delivery scene or in-flight renderer.
import make_scene
make_scene.ROOT='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m1/idempotence'
os.makedirs(make_scene.ROOT+'/out',exist_ok=True)
make_scene.measured_camera_revision(3)
second_camera=hashlib.sha256();second_focus=hashlib.sha256()
for frame in range(1,241):
    scene.frame_set(frame)
    graph=bpy.context.evaluated_depsgraph_get()
    camera=scene.camera.evaluated_get(graph);focus=scene.camera.data.dof.focus_object.evaluated_get(graph)
    second_camera.update(np.asarray(camera.matrix_world,dtype=np.float64).tobytes())
    second_camera.update(np.asarray([scene.camera.data.shift_x],dtype=np.float64).tobytes())
    second_focus.update(np.asarray(focus.matrix_world,dtype=np.float64).tobytes())
report['reapply_camera_identical']=second_camera.hexdigest()==report['camera_hash']
report['reapply_focus_identical']=second_focus.hexdigest()==report['focus_hash']
json.dump(report,open(ROOT+'/out/camera_validation.json','w'),indent=2)
print(json.dumps(report,indent=2),flush=True)
assert report['all_240_frames_contained'] and held and report['reapply_camera_identical'] and report['reapply_focus_identical']
