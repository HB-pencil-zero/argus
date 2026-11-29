import bpy,bmesh,json,hashlib
from pathlib import Path
from mathutils import Vector
R=Path(__file__).resolve().parent;O=R/'out'
bpy.ops.wm.open_mainfile(filepath=str(O/'scene.blend'),load_ui=False)
s=bpy.context.scene;s.frame_set(1)
audit=json.load(open(O/'collision_before_inventory.json'))
audit['fluid'][0]['matrix']=[list(r) for r in bpy.data.objects[audit['fluid'][0]['object']].matrix_basis]
spec={'seed':41,'blender':bpy.app.version_string,'domain':audit['fluid'][0],'sources':[],'colliders':[],'forces':[],'warmup':60,'delivery_frames':240}
for o in s.objects:
 flow=next((m for m in o.modifiers if m.type=='FLUID' and m.fluid_type=='FLOW'),None)
 if flow:
  ent=next(x for x in audit['fluid'] if x['object']==o.name)
  ent['matrix']=[list(r) for r in o.matrix_basis]
  ent['vertices']=[list(v.co) for v in o.data.vertices];ent['faces']=[list(p.vertices) for p in o.data.polygons]
  ent['fuel_animation']=[]
  curve=next(fc for fc in o.animation_data.action.fcurves if fc.data_path.endswith('fuel_amount'))
  for f in range(1,301):ent['fuel_animation'].append(float(curve.evaluate(f)))
  spec['sources'].append(ent)
 if o.name.startswith(('Fire ring moss stone','Fractured charred pine log')):
  bm=bmesh.new()
  for vert in o.data.vertices:bm.verts.new(vert.co)
  result=bmesh.ops.convex_hull(bm,input=list(bm.verts),use_existing_faces=False)
  bmesh.ops.delete(bm,geom=list(set(result.get('geom_interior',[])+result.get('geom_unused',[]))),context='VERTS')
  me=bpy.data.meshes.new('proxy');bm.to_mesh(me);bm.free()
  proxy=bpy.data.objects.new('proxy',me);s.collection.objects.link(proxy)
  dec=proxy.modifiers.new('Low complexity hull','DECIMATE');dec.ratio=min(1,90/max(1,len(me.vertices)))
  bpy.context.view_layer.objects.active=proxy;bpy.ops.object.modifier_apply(modifier=dec.name)
  bm=bmesh.new()
  for vert in proxy.data.vertices:bm.verts.new(vert.co)
  result=bmesh.ops.convex_hull(bm,input=list(bm.verts),use_existing_faces=False)
  bmesh.ops.delete(bm,geom=list(set(result.get('geom_interior',[])+result.get('geom_unused',[]))),context='VERTS');bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.verts.ensure_lookup_table()
  ent={'name':'Collision '+o.name,'source':o.name,'vertices':[list(o.matrix_world@v.co) for v in bm.verts],'faces':[[v.index for v in f.verts] for f in bm.faces],'watertight':all(e.is_manifold for e in bm.edges),'surface_distance':.65,'subframes':0}
  assert ent['watertight'],o.name
  spec['colliders'].append(ent);bm.free();bpy.data.objects.remove(proxy,do_unlink=True)
 if o.type=='EMPTY' and o.field and o.field.type=='TURBULENCE':spec['forces'].append({'name':o.name,'location':list(o.location),'strength':o.field.strength,'size':o.field.size,'noise':o.field.noise,'seed':o.field.seed})
spec['domain']['settings'].update(cache_type='MODULAR',cache_data_format='OPENVDB',cache_noise_format='OPENVDB',cache_frame_start=1,cache_frame_end=300,cache_resumable=True,cfl_condition=1.75,delete_in_obstacle=True)
# Cache paths are runtime storage, not physical configuration.
spec['domain']['settings'].pop('cache_directory',None)
spec['voxel_m']=3.6/160
(O/'collision_config.json').write_text(json.dumps(spec,indent=2,sort_keys=True))
print('EXTRACTED',len(spec['sources']),len(spec['colliders']),flush=True)
