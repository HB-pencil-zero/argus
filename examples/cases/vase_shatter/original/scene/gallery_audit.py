import bpy, os, sys, json, hashlib
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
ROOT=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import floor_audit
TMP='@ARGUS_TMP@/argus_v64_vase_shatter_r1_m2'
ARCH_PREFIXES=('Gallery limestone pier','Pier bronze reveal','Receding overhead lintel','Left gallery wall','Right distant wall','Far wall','Recessed art surround','Muted gallery canvas')
def architecture(obj):
    return obj.name.startswith(ARCH_PREFIXES) or obj.name.startswith('Gallery repair |')
def preservation(names=None):
    scene=bpy.context.scene
    objects=sorted([o for o in scene.objects if not architecture(o) and not o.name.startswith('Gallery light |')],key=lambda o:o.name)
    if names is not None:objects=[o for o in objects if o.name in names]
    meshes={o.name:floor_audit.array_hash([tuple(v.co) for v in o.data.vertices]) for o in objects if o.type=='MESH'}
    digest=hashlib.sha256()
    for frame in range(1,241):
        scene.frame_set(frame)
        graph=bpy.context.evaluated_depsgraph_get()
        for obj in objects:digest.update(np.asarray(obj.evaluated_get(graph).matrix_world,dtype=np.float64).tobytes())
    materials={m.name:floor_audit.node_tree_hash(m.node_tree) for m in bpy.data.materials if m.use_nodes and not m.name.startswith('Gallery repair |')}
    lights={o.name:{'energy':o.data.energy,'color':list(o.data.color),'specular':o.data.specular_factor,'receiver':o.light_linking.receiver_collection.name if o.light_linking.receiver_collection else None} for o in objects if o.type=='LIGHT'}
    scene.frame_set(1)
    return {'names':[o.name for o in objects],'mesh_hashes':meshes,'all_240_transform_hash':digest.hexdigest(),'materials':materials,'lights':lights,'world':floor_audit.node_tree_hash(scene.world.node_tree),'images':{i.name:hashlib.sha256(i.packed_file.data).hexdigest() for i in bpy.data.images if i.packed_file},'render':{'samples':scene.cycles.samples,'device':scene.cycles.device,'resolution':[scene.render.resolution_x,scene.render.resolution_y],'dof':scene.camera.data.dof.use_dof,'fstop':scene.camera.data.dof.aperture_fstop,'lens':scene.camera.data.lens,'look':scene.view_settings.look,'exposure':scene.view_settings.exposure,'volume_step_rate':scene.cycles.volume_step_rate,'bounces':[scene.cycles.transparent_max_bounces,scene.cycles.glossy_bounces,scene.cycles.transmission_bounces,scene.cycles.volume_bounces]},'impact':scene.get('presentation_impact_frame')}
def audit():
    scene=bpy.context.scene
    scene.frame_set(1)
    items=[]
    for o in scene.objects:
        items.append({'name':o.name,'type':o.type,'collections':[c.name for c in o.users_collection],'origin':list(o.location),'dimensions':list(o.dimensions),'materials':[m.name for m in o.data.materials] if o.type=='MESH' else [],'bounds':[list(o.matrix_world@Vector(c)) for c in o.bound_box] if o.type=='MESH' else []})
    shards=[o for o in scene.objects if o.name.startswith('Porcelain shard')]
    low=np.full(3,np.inf);high=np.full(3,-np.inf)
    for frame in range(1,241):
        scene.frame_set(frame);graph=bpy.context.evaluated_depsgraph_get()
        for obj in shards:
            e=obj.evaluated_get(graph)
            bounds=np.array([e.matrix_world@Vector(c) for c in e.bound_box])
            low=np.minimum(low,bounds.min(0));high=np.maximum(high,bounds.max(0))
    projections=[]
    for frame in [1,80,100,159,240]:
        scene.frame_set(frame)
        for obj in scene.objects:
            if architecture(obj):projections.append({'frame':frame,'name':obj.name,'corners':[list(world_to_camera_view(scene,scene.camera,obj.matrix_world@Vector(c))) for c in obj.bound_box]})
    scene.frame_set(1)
    return {'objects':items,'images':[{'name':i.name,'size':list(i.size),'packed':bool(i.packed_file),'filepath':i.filepath} for i in bpy.data.images if i.type!='RENDER_RESULT'],'swept_shard_bounds_m':[low.tolist(),high.tolist()],'architecture_projection':projections,'shards':len(shards),'source':{'rigid_bodies':sum(bool(o.rigid_body) for o in scene.objects),'disk_cache':scene.rigidbody_world.point_cache.use_disk_cache if scene.rigidbody_world else None},'hall_width_m':7.2}
if __name__=='__main__':
    mode=sys.argv[sys.argv.index('--')+1]
    if mode=='before':
        result=audit();json.dump(result,open(ROOT+'/out/gallery_asset_audit.json','w'),indent=2)
        state=preservation();json.dump(state,open(ROOT+'/out/gallery_preservation_before.json','w'),indent=2)
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=TMP+'/baseline.blend')
        print('GALLERY AUDIT',result['swept_shard_bounds_m'],len(result['objects']),result['images'],flush=True)
    else:
        before=json.load(open(ROOT+'/out/gallery_preservation_before.json'));after=preservation(before['names'])
        checks={k:before[k]==after[k] for k in before}
        json.dump({'checks':checks,'all_preserved':all(checks.values()),'state':after},open(ROOT+'/out/gallery_preservation.json','w'),indent=2)
        json.dump(audit(),open(ROOT+'/out/gallery_repaired_audit.json','w'),indent=2)
        print('PRESERVATION',checks,flush=True)
        if not all(checks.values()):raise RuntimeError('Protected scene changed')
