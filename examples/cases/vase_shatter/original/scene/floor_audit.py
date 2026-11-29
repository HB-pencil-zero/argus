import bpy, os, json, hashlib, sys
import numpy as np
ROOT=os.path.dirname(os.path.abspath(__file__))
sc=bpy.context.scene

def array_hash(values):
 return hashlib.sha256(np.asarray(values,dtype=np.float64).tobytes()).hexdigest()

def node_tree_hash(tree):
 nodes=[]
 for node in tree.nodes:
  values=[]
  for socket in node.inputs:
   if not hasattr(socket,'default_value'):continue
   value=socket.default_value
   if hasattr(value,'__len__') and not isinstance(value,str):value=list(value)
   values.append([socket.name,value])
  item={'name':node.name,'type':node.type,'inputs':values}
  if hasattr(node,'color_ramp'):item['ramp']=[[e.position,list(e.color)] for e in node.color_ramp.elements]
  if hasattr(node,'image'):item['image']=node.image.name if node.image else None
  nodes.append(item)
 links=[[l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name] for l in tree.links]
 return hashlib.sha256(json.dumps([nodes,links],sort_keys=True).encode()).hexdigest()

def fingerprint():
 meshes={}
 actions={}
 bodies={}
 for obj in sc.objects:
  if obj.type=='MESH':
   meshes[obj.name]=array_hash([tuple(v.co) for v in obj.data.vertices])
  if obj.animation_data and obj.animation_data.action:
   actions[obj.name]=array_hash([[c.array_index,*k.co,*k.handle_left,*k.handle_right] for c in obj.animation_data.action.fcurves for k in c.keyframe_points])
  if obj.rigid_body:
   body=obj.rigid_body
   bodies[obj.name]={key:getattr(body,key) for key in ['type','collision_shape','friction','restitution','collision_margin','use_margin','mass','kinematic']}
 transform_digest=hashlib.sha256()
 for frame in range(1,241):
  sc.frame_set(frame)
  depsgraph=bpy.context.evaluated_depsgraph_get()
  for obj in sorted(sc.objects,key=lambda o:o.name):
   transform_digest.update(np.asarray(obj.evaluated_get(depsgraph).matrix_world,dtype=np.float64).tobytes())
 floor=bpy.data.objects['Polished limestone floor | collision slab']
 return {'mesh_vertex_hashes':meshes,'action_hashes':actions,'rigid_bodies':bodies,'all_240_evaluated_transform_hash':transform_digest.hexdigest(),'floor_world_vertices':[list(floor.matrix_world@v.co) for v in floor.data.vertices],'camera':{'lens':sc.camera.data.lens,'fstop':sc.camera.data.dof.aperture_fstop},'lights':{l.name:{'energy':l.energy,'color':list(l.color),'specular':l.specular_factor} for l in bpy.data.lights},'non_floor_material_hashes':{m.name:node_tree_hash(m.node_tree) for m in bpy.data.materials if m.use_nodes and m.name!='Honed graphite limestone | calcite veins and polish'},'world_shader_hash':node_tree_hash(sc.world.node_tree),'packed_image_hashes':{i.name:hashlib.sha256(i.packed_file.data).hexdigest() for i in bpy.data.images if i.packed_file},'delivery':{'engine':sc.render.engine,'device':sc.cycles.device,'samples':sc.cycles.samples,'denoising':sc.cycles.use_denoising,'denoiser':sc.cycles.denoiser,'resolution':[sc.render.resolution_x,sc.render.resolution_y],'fps':sc.render.fps,'view':sc.view_settings.view_transform,'look':sc.view_settings.look,'transparent_bounces':sc.cycles.transparent_max_bounces,'motion_blur':sc.render.use_motion_blur,'volume_step_rate':sc.cycles.volume_step_rate}}

if __name__=='__main__':
 args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['before']
 state=fingerprint()
 if args[0]=='before':
  audit={'objects':len(sc.objects),'collections':[c.name for c in bpy.data.collections],'images':[{'name':i.name,'size':list(i.size),'packed':bool(i.packed_file),'filepath':i.filepath} for i in bpy.data.images if i.type!='RENDER_RESULT'],'dimensions':[{'name':o.name,'dimensions':list(o.dimensions),'origin':list(o.location),'materials':[m.name for m in o.data.materials]} for o in sc.objects if o.name in ['Polished limestone floor | collision slab','Walnut museum pedestal']],'shards':sum(o.name.startswith('Porcelain shard') for o in sc.objects),'floor_nodes':[{'name':n.name,'type':n.type,'inputs':{s.name:list(s.default_value) if hasattr(s.default_value,'__len__') else s.default_value for s in n.inputs if hasattr(s,'default_value') and not s.is_linked}} for n in bpy.data.materials['Honed graphite limestone | calcite veins and polish'].node_tree.nodes]}
  json.dump(audit,open(ROOT+'/out/floor_asset_audit.json','w'),indent=2)
  json.dump(state,open(ROOT+'/out/floor_preservation_before.json','w'),indent=2)
  print('Audit',audit['objects'],'objects;',audit['shards'],'shards;',audit['dimensions'],flush=True)
 else:
  before=json.load(open(ROOT+'/out/floor_preservation_before.json'))
  checks={key:state[key]==before[key] for key in before}
  json.dump({'checks':checks,'all_preserved':all(checks.values()),'after':state},open(ROOT+'/out/floor_preservation_after.json','w'),indent=2)
  print('Preservation',checks,flush=True)
  if not all(checks.values()):raise RuntimeError('Preservation failure')
