import bpy, json, os, sys, hashlib
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import floor_audit
ROOT=os.path.dirname(os.path.abspath(__file__))
scene=bpy.context.scene
excluded={'Camera | floor-level gallery dolly','Focus | moving porcelain plane','ShotFocus','Shot framing return | render only'}
def fingerprint():
    state=floor_audit.fingerprint()
    state.pop('camera')
    state['mesh_vertex_hashes'].pop('Shot framing return | render only',None)
    state.pop('all_240_evaluated_transform_hash')
    state['action_hashes']={name:value for name,value in state['action_hashes'].items() if name not in excluded}
    digest=hashlib.sha256()
    objects=sorted([obj for obj in scene.objects if obj.name not in excluded],key=lambda obj:obj.name)
    for frame in range(1,241):
        scene.frame_set(frame)
        graph=bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            digest.update(np.asarray(obj.evaluated_get(graph).matrix_world,dtype=np.float64).tobytes())
    state['non_camera_all_240_transform_hash']=digest.hexdigest()
    state['all_material_hashes']={mat.name:floor_audit.node_tree_hash(mat.node_tree) for mat in bpy.data.materials if mat.use_nodes}
    return state
mode=sys.argv[sys.argv.index('--')+1]
if mode in ['before','after']:
    state=fingerprint()
    if mode=='before':
        json.dump(state,open(ROOT+'/out/camera_preservation_before.json','w'),indent=2)
        scene.frame_set(1)
        graph=bpy.context.evaluated_depsgraph_get()
        audit={'objects':len(scene.objects),'collections':[col.name for col in bpy.data.collections], 'images':[{'name':i.name,'size':list(i.size),'packed':bool(i.packed_file),'filepath':i.filepath} for i in bpy.data.images if i.type!='RENDER_RESULT'], 'objects_audit':[{'name':o.name,'type':o.type,'dimensions':list(o.dimensions),'origin':list(o.location),'vertices':len(o.data.vertices) if o.type=='MESH' else 0,'materials':[m.name for m in o.data.materials] if o.type=='MESH' else []} for o in scene.objects], 'camera':{'lens':scene.camera.data.lens,'sensor_width':scene.camera.data.sensor_width,'sensor_fit':scene.camera.data.sensor_fit,'fstop':scene.camera.data.dof.aperture_fstop}}
        json.dump(audit,open(ROOT+'/out/camera_asset_audit.json','w'),indent=2)
        print('BASELINE AUDIT',audit['objects'], 'objects',sum(item['vertices'] for item in audit['objects_audit']), 'vertices',flush=True)
    else:
        baseline=json.load(open(ROOT+'/out/camera_preservation_before.json'))
        checks={key:state[key]==baseline[key] for key in baseline}
        json.dump({'checks':checks,'all_preserved':all(checks.values()),'state':state},open(ROOT+'/out/camera_preservation_after.json','w'),indent=2)
        print('PRESERVATION',checks,flush=True)
        assert all(checks.values())
else:
    shards=[o for o in scene.objects if o.name.startswith('Porcelain shard')]
    report=[]
    for frame in [1,49,60,65,80,88,100,120,159,240]:
        scene.frame_set(frame)
        graph=bpy.context.evaluated_depsgraph_get()
        points=[]
        for obj in shards:
            evaluated=obj.evaluated_get(graph)
            coords=np.empty(len(evaluated.data.vertices)*3,dtype=np.float32)
            evaluated.data.vertices.foreach_get('co',coords)
            coords=coords.reshape(-1,3)
            matrix=np.asarray(evaluated.matrix_world)
            points.append(coords@matrix[:3,:3].T+matrix[:3,3])
        points=np.concatenate(points)
        view=np.asarray(scene.camera.matrix_world.inverted())
        local=points@view[:3,:3].T+view[:3,3]
        projection=np.asarray(scene.camera.calc_matrix_camera(graph,x=1280,y=720,scale_x=1,scale_y=1))
        clip=np.column_stack([local,np.ones(len(local))])@projection.T
        ndc=clip[:,:2]/clip[:,3:4]*.5+.5
        extremes=[np.argmin(ndc[:,axis]) for axis in [0,1]]+[np.argmax(ndc[:,axis]) for axis in [0,1]]
        api=[world_to_camera_view(scene,scene.camera,Vector(points[index])) for index in extremes]
        bounds=[float(ndc[:,0].min()),float(ndc[:,0].max()),float(ndc[:,1].min()),float(ndc[:,1].max())]
        report.append({'frame':frame,'bounds':bounds,'height_fraction':bounds[3]-bounds[2],'world_min':points.min(axis=0).tolist(),'world_max':points.max(axis=0).tolist(),'api_extremes':[list(p) for p in api], 'vertex_count':len(points),'camera_location':list(scene.camera.location),'camera_rotation':list(scene.camera.rotation_euler),'focus_location':list(scene.camera.data.dof.focus_object.location)})
    json.dump(report,open(ROOT+'/out/camera_projection_'+mode+'.json','w'),indent=2)
    print(json.dumps(report,indent=2),flush=True)
