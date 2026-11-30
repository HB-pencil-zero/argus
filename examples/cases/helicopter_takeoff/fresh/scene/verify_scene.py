import bpy,json,os
from pathlib import Path
s=bpy.context.scene;root=Path(__file__).resolve().parent
r={'scene':str(root/'out/scene.blend'),'settings':{'engine':s.render.engine,'device':s.cycles.device,'samples':s.cycles.samples,'denoising':s.cycles.use_denoising,'view':s.view_settings.view_transform,'look':s.view_settings.look,'resolution':[s.render.resolution_x,s.render.resolution_y],'fps':s.render.fps,'frames':[s.frame_start,s.frame_end],'transparent_bounces':s.cycles.transparent_max_bounces,'transmission_bounces':s.cycles.transmission_bounces,'volume_bounces':s.cycles.volume_bounces,'volume_step_rate':s.cycles.volume_step_rate,'motion_blur':s.render.use_motion_blur,'shutter':s.render.motion_blur_shutter,'dof':s.camera.data.dof.use_dof},'nodes':[],'volume':[],'crown_dimensions':[]}
for g in bpy.data.node_groups:
 if g.name.startswith('Botanical'):
  for n in g.nodes:
   if n.type=='RANDOM_VALUE':
    r['nodes'].append({'group':g.name,'type':n.data_type,'inputs':[(i.name,i.identifier,i.enabled,i.hide_value, list(i.default_value) if hasattr(i.default_value,'__len__') else i.default_value) for i in n.inputs if hasattr(i,'default_value')], 'outputs':[(o.name,o.identifier,o.enabled,[(l.to_node.name,l.to_socket.name) for l in o.links]) for o in n.outputs]})
for ob in s.objects:
 if ob.type=='VOLUME':r['volume'].append({'name':ob.name,'filepath':ob.data.filepath,'exists':os.path.isfile(ob.data.filepath),'sequence':ob.data.is_sequence,'duration':ob.data.frame_duration,'velocity_grid':ob.data.velocity_grid})
for ob in bpy.data.objects:
 if ob.name.startswith('Botanical leaves variant'):
  xs=[v.co.x for v in ob.data.vertices];ys=[v.co.y for v in ob.data.vertices];zs=[v.co.z for v in ob.data.vertices]
  r['crown_dimensions'].append({'name':ob.name,'xyz_m':[max(xs)-min(xs),max(ys)-min(ys),max(zs)-min(zs)],'height_max_m':max(zs)})
r['trajectory_samples']={}
for f in [1,72,168,240]:
 s.frame_set(f);r['trajectory_samples'][str(f)]={'camera':list(s.camera.location),'aircraft':list(bpy.data.objects['RESCUE aircraft animated root'].location)}
(root/'out/scene_verification.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r,indent=2))
