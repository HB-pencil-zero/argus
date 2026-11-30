"""Exact 240-frame preservation fingerprint of all rigid bodies and camera."""
import bpy, os, json, hashlib, struct
s=bpy.context.scene
report={'baked':s.rigidbody_world.point_cache.is_baked,'frames':{},'objects':{},'camera_settings':{},'other_materials':{}}
objects=sorted(s.objects,key=lambda o:o.name)
tracked=[o for o in objects if o.rigid_body or o.type=='CAMERA' or o.name=='Focus | wave contact']
for frame in range(1,241):
 s.frame_set(frame);h=hashlib.sha256()
 for obj in tracked:
  h.update(obj.name.encode());h.update(struct.pack('16f',*[v for row in obj.matrix_world for v in row]))
 report['frames'][str(frame)]=h.hexdigest()
for obj in objects:
 h=hashlib.sha256()
 if obj.type=='MESH':
  for v in obj.data.vertices:h.update(struct.pack('3f',*v.co))
  for poly in obj.data.polygons:h.update(struct.pack(str(len(poly.vertices))+'I',*poly.vertices))
 details={'type':obj.type,'mesh_hash':h.hexdigest(),'dimensions':list(obj.dimensions),'modifiers':[(m.name,m.type) for m in obj.modifiers],'materials':[m.name if m else None for m in getattr(obj.data,'materials',[])]}
 if obj.rigid_body:
  rb=obj.rigid_body;details['rigid_body']={name:getattr(rb,name) for name in ['type','collision_shape','mass','friction','restitution','collision_margin','use_margin','kinematic','enabled']}
 if obj.type=='LIGHT':details['light']={'energy':obj.data.energy,'color':list(obj.data.color),'matrix':[v for row in obj.matrix_world for v in row],'shape':getattr(obj.data,'shape',''),'size':getattr(obj.data,'size',0),'size_y':getattr(obj.data,'size_y',0)}
 report['objects'][obj.name]=details
cam=s.camera.data
report['camera_settings']={n:getattr(cam,n) for n in ['lens','sensor_width','clip_start','clip_end']}
report['camera_settings']['dof']={n:getattr(cam.dof,n) for n in ['use_dof','aperture_fstop','aperture_blades']}
for mat in bpy.data.materials:
 if 'walnut' in mat.name.lower() or not mat.use_nodes:continue
 nodes=[]
 for node in mat.node_tree.nodes:
  inputs={}
  for socket in node.inputs:
   if hasattr(socket,'default_value'):
    value=socket.default_value
    if isinstance(value,(str,int,float,bool)):inputs[socket.name]=value
    elif hasattr(value,'__len__'):inputs[socket.name]=list(value)
  nodes.append({'name':node.name,'type':node.bl_idname,'inputs':inputs})
 report['other_materials'][mat.name]={'nodes':nodes,'links':[(l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name) for l in mat.node_tree.links]}
report['render']={'engine':s.render.engine,'samples':s.cycles.samples,'denoising':s.cycles.use_denoising,'device':s.cycles.device,'view':s.view_settings.view_transform,'look':s.view_settings.look,'motion_blur':s.render.use_motion_blur,'shutter':s.render.motion_blur_shutter,'transparent_bounces':s.cycles.transparent_max_bounces}
json.dump(report,open(os.environ['FINGERPRINT_OUT'],'w'),indent=2)
print('Fingerprint complete',len(tracked),'tracked objects at 240 frames',report['baked'],flush=True)
